import uuid
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.views import APIView
from config.api import success, failure
from services.models import Coiffure, PrestationSalon
from utilisateurs.models import Utilisateur
from utilisateurs.permissions import EstProprietaire, EstCoiffeur
from utilisateurs.security import consume_quota, ip_address
from .models import Salon, MembreSalon, DemandeAdhesion
from .serializers import (SalonPublicSerializer, SalonConfigurationSerializer, CoiffureSerializer,
                          LogoSalonSerializer, NomSalonSerializer, LocalisationSalonSerializer,
                          CatalogueSalonSerializer, CodeAdhesionSerializer, DecisionAdhesionSerializer)
from .onboarding import code_recrutement, hash_code, lien_public, qr_svg, qr_affiche_svg, qr_affiche_pdf, QR_PAPER_SIZES
from abonnements.logic import AbonnementActif, require_active_subscription, subscription_data


def salon_proprietaire(request_or_user, user=None, lock=False):
    request = request_or_user if hasattr(request_or_user, 'session') and hasattr(request_or_user, 'user') else None
    owner = user or (request.user if request else request_or_user)
    rows = Salon.objects.select_for_update() if lock else Salon.objects
    rows = rows.filter(proprietaire=owner)
    selected_id = request.session.get('salon_actif_id') if request else None
    salon = rows.filter(pk=selected_id).first() if selected_id else None
    return salon or rows.order_by('date_creation', 'pk').first()


def configuration(salon, request):
    return {'salon': SalonConfigurationSerializer(salon, context={'request': request}).data if salon else None,
            'catalogue': CoiffureSerializer(Coiffure.objects.filter(actif=True), many=True).data}


def photo_response(photo):
    if not photo:
        raise Http404
    try:
        return FileResponse(photo.open('rb'))
    except FileNotFoundError:
        raise Http404


class SalonPublicView(APIView):
    permission_classes = [AllowAny]
    def get(self, request, slug):
        salon = get_object_or_404(Salon, slug=slug, actif=True, configuration_terminee=True, proprietaire__is_active=True)
        return success(SalonPublicSerializer(salon).data)


class LogoPublicView(APIView):
    permission_classes = [AllowAny]
    def get(self, request, slug):
        salon = get_object_or_404(Salon, slug=slug, actif=True, configuration_terminee=True, proprietaire__is_active=True)
        return photo_response(salon.logo)


class ConfigurationSalonView(APIView):
    permission_classes = [EstProprietaire]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        if not request.user.profil_complet:
            return failure('Complétez votre profil avant de créer le salon.', 403, 'profil_incomplet')
        return success(configuration(salon_proprietaire(request), request))

    def post(self, request):
        if not request.user.profil_complet:
            return failure('Complétez votre profil avant de créer le salon.', 403, 'profil_incomplet')
        step = request.data.get('etape')
        steps = {'logo': (0, LogoSalonSerializer), 'nom': (1, NomSalonSerializer),
                 'localisation': (2, LocalisationSalonSerializer), 'catalogue': (3, CatalogueSalonSerializer),
                 'finaliser': (4, None)}
        if step not in steps:
            return failure('Étape inconnue.', 400)
        minimum, serializer_class = steps[step]
        serializer = serializer_class(data=request.data) if serializer_class else None
        if serializer:
            serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            # Un seul brouillon créé, même si deux onglets démarrent simultanément.
            user = Utilisateur.objects.select_for_update().get(pk=request.user.pk)
            salon = salon_proprietaire(request, user=user, lock=True)
            if not salon:
                if step != 'logo':
                    return failure('Commencez par le logo du salon.', 409, 'ordre_etapes')
                first_salon = not Salon.objects.filter(proprietaire=user).exists()
                salon = Salon(proprietaire=user, nom='Mon salon', slug='s-' + uuid.uuid4().hex[:20],
                              actif=False, configuration_terminee=False, telephone=user.telephone,
                              essai_eligible=first_salon)
            else:
                salon = Salon.objects.select_for_update().get(pk=salon.pk)
            if salon.configuration_terminee and step != 'catalogue':
                return failure('Ce salon est déjà configuré.', 409, 'configuration_terminee')
            if salon.configuration_terminee and not subscription_data(salon)['actif']:
                return failure('Renouvelez votre abonnement à 10 000 FC par mois avant de modifier votre catalogue.', 403)
            if not salon.configuration_terminee and salon.etape_configuration < minimum:
                return failure('Terminez les étapes précédentes avant de continuer.', 409, 'ordre_etapes')
            values = serializer.validated_data if serializer else {}
            if step == 'logo':
                salon.logo = values['logo']
            elif step == 'nom':
                salon.nom = values['nom']
            elif step == 'localisation':
                salon.adresse = values['adresse']
                salon.latitude, salon.longitude = values.get('latitude'), values.get('longitude')
            elif step == 'catalogue':
                salon.devise = values.get('devise', salon.devise)
                chosen = []
                for item in values['prestations']:
                    defaults = {'actif': True}
                    if 'prix' in item:
                        defaults['prix'] = item['prix']
                        defaults['devise_prix'] = salon.devise
                    row, _ = PrestationSalon.objects.update_or_create(salon=salon, coiffure=item['coiffure_id'],
                                                                     defaults=defaults)
                    chosen.append(row.pk)
                salon.prestations.exclude(pk__in=chosen).update(actif=False)
            elif step == 'finaliser':
                if not salon.logo or not salon.nom or not (salon.adresse or salon.latitude is not None and salon.longitude is not None):
                    return failure('Vérifiez l’identité et la localisation du salon.', 400)
                if not salon.prestations.filter(actif=True, coiffure__actif=True).exists():
                    return failure('Choisissez au moins une coiffure.', 400)
                if not salon.configuration_terminee and salon.essai_eligible:
                    salon.essai_debut = timezone.now()
                salon.configuration_terminee = salon.actif = True
                salon.code_hash = hash_code(code_recrutement(salon))
            salon.etape_configuration = max(salon.etape_configuration, minimum + 1)
            salon.save()
        return success(configuration(salon, request), 'Étape enregistrée.')


class LogoConfigurationView(APIView):
    permission_classes = [EstProprietaire]
    def get(self, request):
        salon = salon_proprietaire(request)
        if not salon:
            raise Http404
        return photo_response(salon.logo)


class QrSalonView(APIView):
    permission_classes = [EstProprietaire]
    def get(self, request):
        salon = get_object_or_404(Salon, pk=salon_proprietaire(request).pk,
                                  proprietaire=request.user, configuration_terminee=True, actif=True)
        url = lien_public(salon, request)
        if request.query_params.get('telechargement') == 'pdf':
            paper_size = request.query_params.get('taille', 'A4').upper()
            if paper_size not in QR_PAPER_SIZES:
                return failure('Choisissez un format A5, A4, A3, A2 ou A1.', 400, 'format_papier_invalide')
            response = HttpResponse(qr_affiche_pdf(url, salon.nom, paper_size, salon_logo=salon.logo), content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="affiche-salon-{paper_size}.pdf"'
            response['Cache-Control'] = 'private, no-store'
            return response
        affiche = request.query_params.get('affiche') == '1'
        contenu = qr_affiche_svg(url, salon.nom) if affiche else qr_svg(url)
        response = HttpResponse(contenu, content_type='image/svg+xml')
        filename = 'affiche-salon.svg' if affiche else 'qr-salon.svg'
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        response['Cache-Control'] = 'private, no-store'
        return response


class RenouvelerCodeView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]
    def post(self, request):
        with transaction.atomic():
            selected = salon_proprietaire(request)
            salon = get_object_or_404(Salon.objects.select_for_update(), pk=selected.pk,
                                      proprietaire=request.user, configuration_terminee=True, actif=True)
            require_active_subscription(salon)
            salon.code_nonce = uuid.uuid4()
            salon.code_hash = hash_code(code_recrutement(salon))
            salon.save(update_fields=['code_nonce', 'code_hash'])
        return success({'code_coiffeurs': code_recrutement(salon)}, 'Code renouvelé. Le précédent est invalidé.')


class AdhesionCoiffeurView(APIView):
    permission_classes = [EstCoiffeur]
    def get(self, request):
        member = MembreSalon.objects.filter(coiffeur=request.user, actif=True, salon__actif=True, salon__proprietaire__is_active=True).select_related('salon').first()
        pending = DemandeAdhesion.objects.filter(coiffeur=request.user).select_related('salon').first()
        return success({'salon': {'nom': member.salon.nom} if member else None,
                        'demande': {'salon': pending.salon.nom, 'statut': pending.statut} if pending else None})

    def post(self, request):
        if not consume_quota([('salon-code-ip:' + ip_address(request), 30, 0),
                              ('salon-code-user:' + str(request.user.pk), 10, 0)]):
            return failure('Trop de tentatives. Réessayez plus tard.', 429, 'limite_demandes')
        serializer = CodeAdhesionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            user = Utilisateur.objects.select_for_update().get(pk=request.user.pk)
            if not user.profil_complet:
                return failure('Complétez votre identité et votre numéro WhatsApp avant de demander à rejoindre un salon.', 403)
            if MembreSalon.objects.filter(coiffeur=user).exists():
                return failure('Vous appartenez déjà à un salon.', 409, 'salon_existant')
            salon = Salon.objects.filter(code_hash=hash_code(serializer.validated_data['code']),
                                         actif=True, configuration_terminee=True, proprietaire__is_active=True).first()
            if not salon:
                return failure('Code du salon invalide ou indisponible.', 400, 'code_invalide')
            if not subscription_data(salon)['actif']:
                return failure('Le salon est en lecture seule. Son propriétaire doit renouveler l’abonnement avant de recevoir une demande.', 403, 'abonnement_inactif')
            if DemandeAdhesion.objects.filter(coiffeur=user, statut='EN_ATTENTE').exclude(salon=salon).exists():
                return failure('Une demande est déjà en attente dans un autre salon.', 409, 'demande_existante')
            demande, created = DemandeAdhesion.objects.get_or_create(salon=salon, coiffeur=user)
            if not created and demande.statut in {'REFUSEE', 'ANNULEE'}:
                demande.statut = 'EN_ATTENTE'
                demande.save(update_fields=['statut'])
        return success({'salon': salon.nom, 'statut': demande.statut}, 'Demande envoyée. Le propriétaire doit confirmer votre inscription.')

    def delete(self, request):
        with transaction.atomic():
            user = Utilisateur.objects.select_for_update().get(pk=request.user.pk)
            pending = DemandeAdhesion.objects.select_for_update().filter(coiffeur=user, statut='EN_ATTENTE').first()
            if not pending:
                return failure('Aucune demande en attente à annuler.', 409)
            pending.statut = 'ANNULEE'
            pending.save(update_fields=['statut'])
        return success(message='Demande annulée. Vous pouvez saisir le code de votre salon.')


class EquipeSalonView(APIView):
    permission_classes = [EstProprietaire]
    def get(self, request):
        salon = salon_proprietaire(request)
        if not salon or not salon.configuration_terminee:
            raise Http404
        def person(user):
            return {'nom': ' '.join(v for v in [user.prenom, user.nom, user.post_nom] if v) or user.email,
                    'email': user.email, 'whatsapp': user.telephone, 'utilisateur_id': str(user.pk)}
        members = [{'id': row.pk, **person(row.coiffeur)} for row in salon.equipe.filter(actif=True).select_related('coiffeur')]
        pending = [{'id': str(row.pk), **person(row.coiffeur)} for row in salon.demandes_adhesion.filter(statut='EN_ATTENTE').select_related('coiffeur')]
        return success({'equipe': members, 'demandes': pending})


class DecisionAdhesionView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]
    def post(self, request, demande_id):
        serializer = DecisionAdhesionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        selected = salon_proprietaire(request)
        initial = get_object_or_404(DemandeAdhesion, pk=demande_id, salon_id=selected.pk,
                                    salon__proprietaire=request.user)
        with transaction.atomic():
            # Même ordre de verrouillage que la demande du coiffeur.
            user = Utilisateur.objects.select_for_update().get(pk=initial.coiffeur_id)
            salon = get_object_or_404(Salon.objects.select_for_update(), pk=initial.salon_id,
                                      proprietaire=request.user, actif=True, configuration_terminee=True)
            require_active_subscription(salon)
            demande = DemandeAdhesion.objects.select_for_update().get(pk=initial.pk)
            if demande.statut != 'EN_ATTENTE':
                return failure('Cette demande a déjà été traitée.', 409)
            if serializer.validated_data['decision'] == 'accepter':
                if not user.is_active or user.role != 'COIFFEUR' or not user.profil_complet or MembreSalon.objects.filter(coiffeur=user).exists():
                    return failure('Ce coiffeur ne peut pas être rattaché au salon.', 409)
                MembreSalon.objects.create(salon=salon, coiffeur=user)
                demande.statut = 'ACCEPTEE'
            else:
                demande.statut = 'REFUSEE'
            demande.save(update_fields=['statut'])
        return success({'statut': demande.statut}, 'Demande traitée.')
