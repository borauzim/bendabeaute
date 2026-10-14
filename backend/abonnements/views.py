import hashlib
import io
from decimal import Decimal
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db import IntegrityError
from django.db.models import Sum
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from PIL import Image, ImageOps
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from utilisateurs.permissions import EstProprietaire
from utilisateurs.security import consume_quota
from salons.gestion import owner_salon
from config.api import success, failure
from .logic import subscription_data, OFFRES, OPERATEURS, BENEFICIAIRE
from .models import DemandePaiement
from .ocr import read_receipt, reference_key
from .activation import activate_from_receipt


def abonnement_data(salon):
    balances = {}
    for currency in ['CDF', 'USD']:
        credit = salon.paiements_abonnement.filter(devise=currency, statut='A_COMPLETER', utilise_le__isnull=True).aggregate(total=Sum(f'montant_recu_{currency.lower()}'))['total'] or Decimal('0')
        credit = credit.quantize(Decimal('0.0001'))
        balances[f'credit_{currency.lower()}'] = str(credit)
        balances[f'reste_mensuel_{currency.lower()}'] = str(max(Decimal('0'), Decimal(OFFRES['MENSUEL'][f'montant_{currency.lower()}']) - credit))
    return {**subscription_data(salon), 'instructions_paiement': settings.SALONPRO_PAYMENT_INSTRUCTIONS,
            **balances,
            'offres': [{'code': code, **offer} for code, offer in OFFRES.items()],
            'operateurs': [{'code': code, **operator} for code, operator in OPERATEURS.items()],
            'beneficiaire': BENEFICIAIRE,
            'paiements': [{'id': str(row.pk), 'reference': row.reference, 'statut': row.statut,
                           'offre': row.offre, 'operateur': row.operateur, 'analyse_statut': row.analyse_statut,
                           'analyse': {key: row.analyse.get(key) for key in ['reference', 'beneficiaire', 'montant_cdf', 'montant_usd', 'montant', 'devise', 'mois_detectes', 'controles', 'date_transfert', 'heure_transfert', 'date_heure_transfert', 'format_capture', 'activation', 'raisons_refus', 'annulation', 'cumul_cdf', 'reste_cdf', 'cumul', 'reste', 'paiement_activation']},
                           'preuve_url': f'/api/abonnements/{row.pk}/preuve/' if row.preuve else None,
                           'montant_cdf': row.montant_cdf, 'devise': row.devise,
                           'montant_tarif': OFFRES[row.offre][f'montant_{row.devise.lower()}'],
                           'montant_recu': str(getattr(row, f'montant_recu_{row.devise.lower()}')) if getattr(row, f'montant_recu_{row.devise.lower()}') is not None else None,
                           'montant_recu_cdf': str(row.montant_recu_cdf) if row.montant_recu_cdf is not None else None, 'date_creation': row.date_creation}
                          for row in salon.paiements_abonnement.all()[:20]]}


class PaiementSerializer(serializers.Serializer):
    offre = serializers.ChoiceField(choices=list(OFFRES))
    operateur = serializers.ChoiceField(choices=list(OPERATEURS))
    preuve = serializers.ImageField()

    def validate_preuve(self, value):
        width, height = value.image.size
        if value.size > 8 * 1024 * 1024 or value.image.format not in {'PNG', 'JPEG', 'WEBP'}:
            raise serializers.ValidationError('Choisissez une capture PNG, JPEG ou WebP de 8 Mo maximum.')
        if width * height > 12000000 or min(width, height) < 150:
            raise serializers.ValidationError('La capture doit être lisible, avec au moins 150 pixels de côté et 12 millions de pixels maximum.')
        return value


class AbonnementView(APIView):
    permission_classes = [EstProprietaire]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        return success(abonnement_data(owner_salon(request.user)))

    def post(self, request):
        serializer = PaiementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        salon = owner_salon(request.user)
        if not consume_quota([(f'preuve-paiement:{request.user.pk}', 10, 0)]):
            return failure('Trop de tentatives. Réessayez dans une heure.', 429)
        upload = data['preuve']; upload.seek(0)
        with Image.open(upload) as image:
            image = ImageOps.exif_transpose(image).convert('RGB')
            pixel_hash = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
            output = io.BytesIO(); image.save(output, format='PNG'); image_bytes = output.getvalue()
        def duplicate_response():
            prior = DemandePaiement.objects.filter(preuve_hash=pixel_hash).first()
            if prior:
                if prior.salon_id == salon.pk and prior.operateur == data['operateur']:
                    return success(abonnement_data(salon), 'Cette preuve a déjà été reçue.')
                return failure('Cette preuve a déjà été utilisée pour un paiement.', 409)
            return None
        duplicate = duplicate_response()
        if duplicate is not None:
            return duplicate
        if salon.paiements_abonnement.filter(statut='EN_ATTENTE').exists():
            return failure('Une capture est déjà en cours de vérification.', 409)
        analysis = read_receipt(image_bytes, data['operateur'], data['offre'])
        if analysis['statut'] == 'INDISPONIBLE':
            return failure('La vérification des captures est momentanément indisponible. Votre image n’a pas été enregistrée. Réessayez lorsque le service sera disponible avec une capture complète et lisible du transfert.', 503, code='analyse_indisponible')
        if analysis.get('format_capture') is not True:
            causes = ' '.join(analysis.get('raisons_refus') or [])
            return failure('Image non conforme. ' + causes + ' Veuillez envoyer une capture complète et lisible du SMS de transfert envoyé. Les photos de personnes, d’animaux ou d’objets ne sont pas acceptées.', 422, code='capture_non_conforme')
        if analysis['statut'] != 'CONFORME':
            return failure('Capture non conforme. ' + ' '.join(analysis.get('raisons_refus') or ['Les informations du transfert sont incomplètes ou incohérentes.']) + ' Veuillez envoyer une capture conforme, complète et lisible du transfert.', 422, code='transfert_non_conforme')
        # La durée dépend du montant effectivement envoyé, même si une autre offre était sélectionnée.
        data['offre'] = analysis.get('offre_detectee') or 'MENSUEL'
        reference = analysis.get('reference') or ''
        key = reference_key(data['operateur'], reference)
        content = None
        try:
            with transaction.atomic():
                salon = owner_salon(request.user, lock=True)
                duplicate = duplicate_response()
                if duplicate is not None:
                    return duplicate
                if salon.paiements_abonnement.filter(statut='EN_ATTENTE').exists():
                    return failure('Une capture est déjà en cours de vérification.', 409)
                if key and DemandePaiement.objects.filter(reference_cle=key).exists():
                    return failure('Ce transfert a déjà été présenté. Chaque transfert ne peut servir qu’une fois.', 409)
                payment = DemandePaiement(salon=salon, offre=data['offre'], operateur=data['operateur'],
                    devise=analysis.get('devise', 'CDF'),
                    reference=reference, reference_cle=key, preuve_hash=pixel_hash,
                    montant_cdf=OFFRES[data['offre']]['montant_cdf'], analyse_statut=analysis['statut'], analyse=analysis)
                payment.preuve.save(f'{payment.pk}.png', ContentFile(image_bytes), save=False)
                content = payment.preuve
                payment.save()
                activated = activate_from_receipt(payment.pk)
        except IntegrityError:
            if content:
                content.storage.delete(content.name)
            return failure('Cette preuve ou ce transfert a déjà été reçu.', 409)
        except Exception:
            if content:
                content.storage.delete(content.name)
            raise
        salon.refresh_from_db()
        result = abonnement_data(salon)
        if activated:
            message = 'Abonnement activé automatiquement après addition des transferts conformes.'
        elif Decimal(result[f'credit_{payment.devise.lower()}']) > 0:
            unit = '$' if payment.devise == 'USD' else 'FC'
            message = f'Versement validé. Total reçu : {result[f"credit_{payment.devise.lower()}"]} {unit}. Complétez {result[f"reste_mensuel_{payment.devise.lower()}"]} {unit} puis ajoutez la capture du nouveau transfert.'
        else:
            message = 'Capture reçue pour vérification, sans activation automatique.'
        return success(result, message, 201)


class PreuveView(APIView):
    def get(self, request, pk):
        if not request.user.is_authenticated or not request.user.is_active:
            return failure('Connectez-vous pour consulter cette preuve.', 403)
        rows = DemandePaiement.objects.all()
        if not (request.user.is_staff and request.user.has_perm('abonnements.view_demandepaiement')):
            if request.user.role != 'PROPRIETAIRE':
                return failure('Accès réservé au propriétaire.', 403)
            rows = rows.filter(salon__proprietaire=request.user)
        payment = get_object_or_404(rows, pk=pk)
        if not payment.preuve:
            return failure('Aucune capture pour ce paiement.', 404)
        try:
            response = FileResponse(payment.preuve.open('rb'), content_type='image/png')
        except FileNotFoundError:
            return failure('Capture indisponible.', 404)
        response['X-Content-Type-Options'] = 'nosniff'
        return response
