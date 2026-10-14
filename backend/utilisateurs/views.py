import secrets
from datetime import timedelta
from django.conf import settings
from django.http import FileResponse, Http404
from django.contrib.auth import login, logout
from .emails import envoyer_code_connexion
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from rest_framework.permissions import AllowAny
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework.views import APIView
from config.api import success, failure
from .models import OTPChallenge, Utilisateur
from .otp import OTP_CODE_LENGTH
from .security import consume_quota, digest, ip_address
from .serializers import DemandeOTPSerializer, VerificationOTPSerializer, GoogleSerializer, RoleSerializer, UtilisateurSerializer, ProfilProprietaireSerializer
from .permissions import EstProprietaire
from .permissions import EstCoiffeur
from .serializers import ProfilCoiffeurSerializer

class GoogleTransport(GoogleRequest):
    def __call__(self, *args, **kwargs):
        kwargs.setdefault('timeout', 10)
        return super().__call__(*args, **kwargs)

def user_data(user):
    if user.is_staff:
        return {'utilisateur': UtilisateurSerializer(user).data,
                'choix_role_requis': False, 'profil_requis': False,
                'redirection': '/administration/' if user.is_active and user.is_superuser else '/'}
    profile_required = user.role in {'PROPRIETAIRE', 'COIFFEUR'} and not user.profil_complet
    salon_required = user.role == 'PROPRIETAIRE' and not profile_required and not user.salons_possedes.filter(configuration_terminee=True, actif=True).exists()
    return {'utilisateur': UtilisateurSerializer(user).data,
            'choix_role_requis': not bool(user.role),
            'profil_requis': profile_required,
            'salon_requis': salon_required,
            'redirection': '/' if profile_required else '/proprietaire/configuration/' if salon_required else {
                'PROPRIETAIRE': '/proprietaire/', 'COIFFEUR': '/coiffeur/'}.get(user.role, '/')}


def establish_session(request, user):
    login(request, user, backend='utilisateurs.authentication.PasswordlessBackend')
    return success(user_data(user), 'Connexion réussie.')

@method_decorator(csrf_protect, name='dispatch')
class PublicAuthView(APIView):
    # DRF ne vérifie pas le CSRF d'un anonyme : csrf_protect est donc explicite.
    permission_classes = [AllowAny]

class ConfigurationView(PublicAuthView):
    def get(self, request):
        nonce = request.session.get('google_nonce')
        if not nonce:
            nonce = secrets.token_urlsafe(32)
            request.session['google_nonce'] = nonce
        return success({'csrf_token': get_token(request),
                        'google_client_id': settings.GOOGLE_CLIENT_ID,
                        'google_nonce': nonce,
                        'otp_code_length': OTP_CODE_LENGTH,
                        'otp_resend_delay': settings.OTP_REQUEST_COOLDOWN})

class DemanderOTPView(PublicAuthView):
    def post(self, request):
        serializer = DemandeOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        if not consume_quota([
            ('otp-email:' + email, settings.OTP_EMAIL_HOURLY_LIMIT, settings.OTP_REQUEST_COOLDOWN),
            ('otp-ip:' + ip_address(request), settings.OTP_IP_HOURLY_LIMIT, 0),
        ]):
            return failure('Trop de demandes. Veuillez patienter avant de réessayer.', 429, 'limite_demandes')
        now = timezone.now()
        code = f'{secrets.randbelow(10 ** OTP_CODE_LENGTH):0{OTP_CODE_LENGTH}d}'
        with transaction.atomic():
            OTPChallenge.objects.filter(email=email, utilise_le__isnull=True).update(utilise_le=now)
            challenge = OTPChallenge(email=email, expire_le=now + timedelta(seconds=settings.OTP_TTL_SECONDS))
            challenge.code_hash = digest(f'{challenge.id}:{code}', 'otp-code')
            challenge.save()
        try:
            envoyer_code_connexion(email, code, settings.OTP_TTL_SECONDS)
        except Exception:
            # Ne jamais journaliser le code, la configuration SMTP ou une exception sensible.
            challenge.utilise_le = timezone.now()
            challenge.save(update_fields=['utilise_le'])
            return failure('Envoi indisponible. Veuillez réessayer plus tard.', 503, 'email_indisponible')
        return success({'challenge_id': str(challenge.id), 'expire_dans': settings.OTP_TTL_SECONDS,
                        'renvoi_dans': settings.OTP_REQUEST_COOLDOWN},
                       'Un code vient de vous être envoyé.')

class VerifierOTPView(PublicAuthView):
    def post(self, request):
        serializer = VerificationOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not consume_quota([('verification-ip:' + ip_address(request), 60, 0)]):
            return failure('Trop de tentatives. Réessayez plus tard.', 429, 'limite_tentatives')
        values = serializer.validated_data
        with transaction.atomic():
            challenge = OTPChallenge.objects.select_for_update().filter(pk=values['challenge_id']).first()
            now = timezone.now()
            if not challenge or challenge.utilise_le or challenge.expire_le <= now or challenge.tentatives >= settings.OTP_MAX_ATTEMPTS:
                return failure('Code invalide ou expiré. Demandez un nouveau code.', 400, 'otp_invalide')
            challenge.tentatives += 1
            valid = constant_time_compare(challenge.code_hash, digest(f'{challenge.id}:{values["code"]}', 'otp-code'))
            if valid or challenge.tentatives >= settings.OTP_MAX_ATTEMPTS:
                challenge.utilise_le = now
            challenge.save(update_fields=['tentatives', 'utilise_le'])
            if not valid:
                return failure('Code invalide ou expiré.', 400, 'otp_invalide')
            user, _ = Utilisateur.objects.get_or_create(email=challenge.email)
            if user.is_staff and not user.is_superuser:
                return failure('Ce compte ne peut pas se connecter à Benda Beauté.', 403, 'compte_administrateur')
            if not user.is_staff and user.has_usable_password():
                user.set_unusable_password()
                user.save(update_fields=['password'])
            if not user.is_active:
                return failure('Connexion indisponible pour ce compte.', 403, 'compte_inactif')
        return establish_session(request, user)

class GoogleView(PublicAuthView):
    def post(self, request):
        if not settings.GOOGLE_CLIENT_ID:
            return failure('La connexion Google sera bientôt disponible.', 503, 'google_non_configure')
        serializer = GoogleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not consume_quota([('google-ip:' + ip_address(request), 30, 0)]):
            return failure('Trop de tentatives. Réessayez plus tard.', 429, 'limite_tentatives')
        nonce = request.session.get('google_nonce')
        try:
            claims = id_token.verify_oauth2_token(serializer.validated_data['credential'], GoogleTransport(), settings.GOOGLE_CLIENT_ID)
        except ValueError:
            return failure('Connexion Google invalide.', 400, 'google_invalide')
        except Exception:
            return failure('Google est temporairement indisponible.', 503, 'google_indisponible')
        if (not nonce or not constant_time_compare(claims.get('nonce', ''), nonce)
                or claims.get('iss') not in ['accounts.google.com', 'https://accounts.google.com']
                or not claims.get('sub') or claims.get('email_verified') is not True):
            return failure('Connexion Google invalide.', 400, 'google_invalide')
        email_serializer = DemandeOTPSerializer(data={'email': claims.get('email', '')})
        email_serializer.is_valid(raise_exception=True)
        email = email_serializer.validated_data['email']
        # Google n'est pas autorité pour une adresse tierce sans domaine Workspace.
        if not (email.endswith('@gmail.com') or claims.get('hd')):
            return failure('Pour cette adresse, utilisez le code envoyé par email.', 400, 'verification_email_requise')
        with transaction.atomic():
            if Utilisateur.objects.filter(google_sub=claims['sub']).exclude(email=email).exists():
                return failure('Utilisez votre adresse email de connexion habituelle.', 409, 'identite_deja_liee')
            user, _ = Utilisateur.objects.get_or_create(email=email)
            user = Utilisateur.objects.select_for_update().get(pk=user.pk)
            if not user.is_active or (user.google_sub and user.google_sub != claims['sub']):
                return failure('Connexion indisponible pour ce compte.', 403, 'compte_inactif')
            if Utilisateur.objects.exclude(pk=user.pk).filter(google_sub=claims['sub']).exists():
                return failure('Utilisez votre adresse email de connexion habituelle.', 409, 'identite_deja_liee')
            if user.is_staff and not user.is_superuser:
                return failure('Ce compte ne peut pas se connecter à Benda Beauté.', 403, 'compte_administrateur')
            user.google_sub = claims['sub']
            if user.is_staff:
                user.save(update_fields=['google_sub'])
            else:
                user.set_unusable_password()
                user.save(update_fields=['google_sub', 'password'])
        request.session.pop('google_nonce', None)
        return establish_session(request, user)

class MoiView(APIView):
    def get(self, request):
        return success(user_data(request.user))

class RoleView(APIView):
    def post(self, request):
        serializer = RoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = serializer.validated_data['role']
        with transaction.atomic():
            user = Utilisateur.objects.select_for_update().get(pk=request.user.pk)
            if user.role and user.role != role:
                return failure('Votre rôle a déjà été défini.', 409, 'role_definitif')
            user.role = role
            user.save(update_fields=['role'])
        return success(user_data(user), 'Votre espace est prêt.')

class DeconnexionView(APIView):
    def post(self, request):
        logout(request)
        return success(message='Vous êtes déconnecté.')


class ProfilProprietaireView(APIView):
    permission_classes = [EstProprietaire]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        with transaction.atomic():
            user = Utilisateur.objects.select_for_update().get(pk=request.user.pk)
            serializer = ProfilProprietaireSerializer(user, data=request.data)
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
        return success(user_data(user), 'Votre profil a été enregistré.')


class ProfilCoiffeurView(APIView):
    permission_classes = [EstCoiffeur]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        with transaction.atomic():
            user = Utilisateur.objects.select_for_update().get(pk=request.user.pk)
            serializer = ProfilCoiffeurSerializer(user, data=request.data)
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
        return success(user_data(user), 'Votre profil coiffeur a été enregistré.')


class PhotoProfilView(APIView):
    def get(self, request):
        photo = request.user.photo
        if not photo:
            raise Http404
        try:
            handle = photo.open('rb')
        except FileNotFoundError:
            raise Http404
        response = FileResponse(handle)
        response['Cache-Control'] = 'no-store, private'
        return response
