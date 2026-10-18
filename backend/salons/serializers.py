from decimal import Decimal
from rest_framework import serializers
from services.models import Coiffure, PrestationSalon
from .models import Salon
from .onboarding import code_recrutement, lien_public


class CoiffureSerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()
    def get_photo_url(self, obj):
        return f'/api/services/coiffures/{obj.pk}/photo/' if obj.photo else None

    class Meta:
        model = Coiffure
        fields = ['id', 'code', 'nom', 'categorie', 'description', 'symbole', 'public', 'photo_url', 'photo_generee']


class PrestationSerializer(serializers.ModelSerializer):
    coiffure = CoiffureSerializer(read_only=True)
    class Meta:
        model = PrestationSalon
        fields = ['coiffure', 'prix', 'devise_prix']


class SalonPublicSerializer(serializers.ModelSerializer):
    url = serializers.CharField(source='get_absolute_url', read_only=True)
    logo_url = serializers.SerializerMethodField()
    prestations = serializers.SerializerMethodField()
    def get_logo_url(self, obj):
        return f'/api/salons/{obj.slug}/logo/' if obj.logo else None
    def get_prestations(self, obj):
        return PrestationSerializer(obj.prestations.filter(actif=True, coiffure__actif=True).select_related('coiffure'), many=True).data
    class Meta:
        model = Salon
        fields = ['nom', 'slug', 'description', 'adresse', 'latitude', 'longitude', 'telephone', 'horaires', 'devise', 'url', 'logo_url', 'prestations']


class SalonConfigurationSerializer(SalonPublicSerializer):
    url_publique = serializers.SerializerMethodField()
    code_coiffeurs = serializers.SerializerMethodField()
    def get_url_publique(self, obj):
        return lien_public(obj, self.context['request']) if obj.configuration_terminee else None
    def get_logo_url(self, obj):
        return '/api/salons/configuration/logo/' if obj.logo else None
    def get_code_coiffeurs(self, obj):
        return code_recrutement(obj) if obj.configuration_terminee and obj.code_hash else None
    class Meta(SalonPublicSerializer.Meta):
        fields = SalonPublicSerializer.Meta.fields + ['id', 'configuration_terminee', 'etape_configuration', 'essai_eligible', 'url_publique', 'code_coiffeurs']


class LogoSalonSerializer(serializers.Serializer):
    logo = serializers.ImageField()
    def validate_logo(self, value):
        if value.size > 5 * 1024 * 1024 or value.image.format not in {'JPEG', 'PNG', 'WEBP'}:
            raise serializers.ValidationError('Choisissez un logo JPEG, PNG ou WebP de 5 Mo maximum.')
        return value


class NomSalonSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=180)


class LocalisationSalonSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=['adresse', 'gps'])
    adresse = serializers.CharField(max_length=1000, required=False, allow_blank=True, default='')
    latitude = serializers.DecimalField(max_digits=10, decimal_places=7, min_value=Decimal('-90'), max_value=Decimal('90'), required=False, allow_null=True)
    longitude = serializers.DecimalField(max_digits=10, decimal_places=7, min_value=Decimal('-180'), max_value=Decimal('180'), required=False, allow_null=True)
    def validate(self, attrs):
        if attrs['mode'] == 'adresse' and not attrs['adresse']:
            raise serializers.ValidationError({'adresse': 'Saisissez l’adresse de votre salon.'})
        if attrs['mode'] == 'gps' and (attrs.get('latitude') is None or attrs.get('longitude') is None):
            raise serializers.ValidationError('Récupérez votre position ou choisissez la saisie d’adresse.')
        if attrs['mode'] == 'adresse':
            attrs['latitude'] = attrs['longitude'] = None
        return attrs


class PrixCoiffureSerializer(serializers.Serializer):
    coiffure_id = serializers.PrimaryKeyRelatedField(queryset=Coiffure.objects.filter(actif=True))
    prix = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0'), required=False, allow_null=True)


class CatalogueSalonSerializer(serializers.Serializer):
    devise = serializers.ChoiceField(choices=['CDF', 'USD', 'EUR'], required=False)
    prestations = PrixCoiffureSerializer(many=True, allow_empty=False)
    def validate_prestations(self, value):
        keys = [item['coiffure_id'].pk for item in value]
        if len(set(keys)) != len(keys):
            raise serializers.ValidationError('Sélectionnez chaque coiffure une seule fois.')
        return value


class CodeAdhesionSerializer(serializers.Serializer):
    code = serializers.RegexField(r'^SP-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}$')


class DecisionAdhesionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=['accepter', 'refuser'])
