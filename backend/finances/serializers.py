from decimal import Decimal, ROUND_HALF_UP
from unicodedata import normalize
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from salons.models import MembreSalon
from services.models import PrestationSalon
from utilisateurs.models import Utilisateur
from .models import CategorieDepense, MouvementFinancier


CENT = Decimal('0.01')


def valuations(amount, currency, rate):
    cdf = amount if currency == 'CDF' else amount * rate
    usd = amount if currency == 'USD' else amount / rate
    return cdf.quantize(CENT, rounding=ROUND_HALF_UP), usd.quantize(CENT, rounding=ROUND_HALF_UP)


class CategorieSerializer(serializers.ModelSerializer):
    personnalisee = serializers.SerializerMethodField()

    def get_personnalisee(self, obj):
        return obj.salon_id is not None

    class Meta:
        model = CategorieDepense
        fields = ['id', 'nom', 'actif', 'personnalisee']
        read_only_fields = ['id', 'personnalisee']
        validators = []

    def validate_nom(self, value):
        rows = CategorieDepense.objects.filter(Q(salon=None) | Q(salon=self.context['salon']))
        if self.instance:
            rows = rows.exclude(pk=self.instance.pk)
        if any(normalize('NFKC', name).casefold() == normalize('NFKC', value).casefold() for name in rows.values_list('nom', flat=True)):
            raise serializers.ValidationError('Cette catégorie existe déjà.')
        return value


class MouvementSerializer(serializers.ModelSerializer):
    categorie_nom = serializers.CharField(source='categorie.nom', read_only=True, default='')
    coiffeur_nom = serializers.SerializerMethodField()

    def get_coiffeur_nom(self, obj):
        if not obj.coiffeur:
            return ''
        return ' '.join(value for value in [obj.coiffeur.prenom, obj.coiffeur.nom, obj.coiffeur.post_nom] if value) or obj.coiffeur.email

    class Meta:
        model = MouvementFinancier
        fields = ['id', 'type', 'libelle', 'montant', 'devise', 'taux_change', 'montant_cdf', 'montant_usd',
                  'date', 'categorie', 'categorie_nom', 'prestation', 'coiffeur', 'coiffeur_nom', 'quantite',
                  'mode_paiement', 'note', 'annule', 'motif_annulation', 'cree_le', 'modifie_le', 'revision']


class MouvementInputSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=MouvementFinancier.Type.choices)
    libelle = serializers.CharField(max_length=180)
    montant = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal('0.01'))
    devise = serializers.ChoiceField(choices=['CDF', 'USD'])
    date = serializers.DateField()
    categorie = serializers.IntegerField(min_value=1, allow_null=True, required=False, default=None)
    prestation = serializers.IntegerField(min_value=1, allow_null=True, required=False, default=None)
    coiffeur = serializers.UUIDField(allow_null=True, required=False, default=None)
    quantite = serializers.IntegerField(min_value=1, max_value=1000, required=False, default=1)
    mode_paiement = serializers.ChoiceField(choices=['ESPECES', 'MOBILE_MONEY', 'BANQUE'], required=False, default='ESPECES')
    note = serializers.CharField(max_length=2000, allow_blank=True, required=False, default='')
    cle_operation = serializers.UUIDField(required=False)
    revision = serializers.IntegerField(min_value=1, required=False)

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('La date ne peut pas être dans le futur.')
        return value

    def validate(self, values):
        salon = self.context['salon']
        if values['type'] == 'DEPENSE':
            if not values.get('categorie'):
                raise serializers.ValidationError({'categorie': 'Choisissez une catégorie de dépense.'})
            categories = CategorieDepense.objects.filter(Q(salon=salon) | Q(salon=None), pk=values['categorie'])
            previous = self.context.get('instance')
            category = categories.first() if previous and previous.categorie_id == values['categorie'] else categories.filter(actif=True).first()
            if not category:
                raise serializers.ValidationError({'categorie': 'Cette catégorie est indisponible.'})
            values['categorie'] = category
            if values.get('prestation') or values.get('coiffeur'):
                raise serializers.ValidationError('Une dépense ne peut pas être une vente de coiffure.')
        else:
            if values.get('categorie'):
                raise serializers.ValidationError('Une recette ne doit pas avoir de catégorie de dépense.')
            if values.get('prestation'):
                items = PrestationSalon.objects.filter(pk=values['prestation'], salon=salon)
                previous = self.context.get('instance')
                item = items.first() if previous and previous.prestation_id == values['prestation'] else items.filter(actif=True, coiffure__actif=True).first()
                if not item:
                    raise serializers.ValidationError({'prestation': 'Cette prestation ne fait pas partie de votre salon.'})
                values['prestation'] = item
            if values.get('coiffeur'):
                previous = self.context.get('instance')
                member = MembreSalon.objects.filter(salon=salon, coiffeur_id=values['coiffeur'], actif=True, coiffeur__is_active=True).first()
                if not member and not (previous and previous.coiffeur_id == values['coiffeur']):
                    raise serializers.ValidationError({'coiffeur': 'Ce coiffeur ne fait pas partie de votre équipe.'})
                values['coiffeur'] = member.coiffeur if member else previous.coiffeur
        # Les relations ont été vérifiées avant la création des objets.
        return values


class PeriodeSerializer(serializers.Serializer):
    debut = serializers.DateField(required=False)
    fin = serializers.DateField(required=False)
    type = serializers.ChoiceField(choices=['', 'DEPENSE', 'RECETTE'], required=False, allow_blank=True)
    categorie = serializers.IntegerField(min_value=1, required=False)
    recherche = serializers.CharField(max_length=180, required=False, allow_blank=True)
    annules = serializers.BooleanField(required=False, default=False)
    page = serializers.IntegerField(min_value=1, max_value=100000, required=False, default=1)

    def validate(self, attrs):
        if attrs.get('debut') and attrs.get('fin') and attrs['debut'] > attrs['fin']:
            raise serializers.ValidationError('La date de début doit précéder la date de fin.')
        if attrs.get('debut') and attrs.get('fin') and (attrs['fin'] - attrs['debut']).days > 3660:
            raise serializers.ValidationError('Choisissez une période de dix ans maximum.')
        return attrs
