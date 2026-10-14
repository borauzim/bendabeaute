import re
from django.utils import timezone
from rest_framework import serializers
from .models import Utilisateur
from .otp import OTP_CODE_LENGTH

class DemandeOTPSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    def validate_email(self, value):
        return value.strip().lower()

class VerificationOTPSerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()
    code = serializers.RegexField(
        rf'^[0-9]{{{OTP_CODE_LENGTH}}}$',
        min_length=OTP_CODE_LENGTH, max_length=OTP_CODE_LENGTH, trim_whitespace=False,
        error_messages={
            'invalid': 'Saisissez un code composé de 6 chiffres.',
            'min_length': 'Saisissez un code composé de 6 chiffres.',
            'max_length': 'Saisissez un code composé de 6 chiffres.',
        },
    )

class GoogleSerializer(serializers.Serializer):
    credential = serializers.CharField(max_length=10000, trim_whitespace=False)

class RoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Utilisateur.Role.choices)

class ProfilProprietaireSerializer(serializers.ModelSerializer):
    nom = serializers.CharField(max_length=150)
    post_nom = serializers.CharField(max_length=150)
    prenom = serializers.CharField(max_length=150)
    date_naissance = serializers.DateField()
    telephones = serializers.JSONField()
    photo = serializers.ImageField(required=False)

    class Meta:
        model = Utilisateur
        fields = ['nom', 'post_nom', 'prenom', 'date_naissance', 'telephones', 'photo']

    def validate_date_naissance(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('La date de naissance ne peut pas être dans le futur.')
        return value

    def validate_telephones(self, value):
        if not isinstance(value, list) or not 1 <= len(value) <= 10:
            raise serializers.ValidationError('Renseignez entre 1 et 10 numéros de téléphone.')
        numbers = []
        for number in value:
            if not isinstance(number, str):
                raise serializers.ValidationError('Chaque numéro doit être du texte.')
            normalized = re.sub(r'[\s().-]', '', number)
            if not re.fullmatch(r'\+?[0-9]{7,15}', normalized):
                raise serializers.ValidationError('Utilisez de 7 à 15 chiffres, avec un indicatif + si nécessaire.')
            if normalized in numbers:
                raise serializers.ValidationError('Un même numéro ne peut pas être renseigné plusieurs fois.')
            numbers.append(normalized)
        return numbers

    def validate_photo(self, value):
        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError('La photo doit faire au maximum 5 Mo.')
        if value.image.format not in {'JPEG', 'PNG', 'WEBP'}:
            raise serializers.ValidationError('Choisissez une photo JPEG, PNG ou WebP.')
        return value

    def validate(self, attrs):
        if not attrs.get('photo') and not self.instance.photo:
            raise serializers.ValidationError({'photo': 'Ajoutez votre photo de profil.'})
        return attrs

    def update(self, instance, validated_data):
        # Le premier numéro reste compatible avec les fonctions existantes.
        validated_data['telephone'] = validated_data['telephones'][0]
        return super().update(instance, validated_data)


class ProfilCoiffeurSerializer(ProfilProprietaireSerializer):
    def validate_telephones(self, value):
        numbers = super().validate_telephones(value)
        if len(numbers) != 1:
            raise serializers.ValidationError('Renseignez votre unique numéro WhatsApp principal.')
        number = numbers[0]
        if number.startswith('00'):
            number = '+' + number[2:]
        elif re.fullmatch(r'0\d{9}', number):
            number = '+243' + number[1:]
        if not re.fullmatch(r'\+[1-9][0-9]{6,14}', number):
            raise serializers.ValidationError('Indiquez votre numéro WhatsApp avec son indicatif (ex. +243812345678), ou un numéro congolais de 10 chiffres commençant par 0.')
        return [number]

    def validate_photo(self, value):
        value = super().validate_photo(value)
        if value.image.width * value.image.height > 12000000:
            raise serializers.ValidationError('Choisissez une photo de 12 millions de pixels maximum.')
        return value


class UtilisateurSerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()
    profil_complet = serializers.BooleanField(read_only=True)

    def get_photo_url(self, obj):
        return '/api/auth/profil/photo/' if obj.photo else None

    class Meta:
        model = Utilisateur
        fields = ['id', 'email', 'nom', 'post_nom', 'prenom', 'date_naissance', 'telephone',
                  'telephones', 'photo_url', 'profil_complet', 'role', 'date_creation', 'last_login']
        read_only_fields = fields
