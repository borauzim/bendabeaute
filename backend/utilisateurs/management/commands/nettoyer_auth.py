from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from utilisateurs.models import OTPChallenge, AuthQuota
from salons.models import InvitationSalon

class Command(BaseCommand):
    help = 'Supprime les challenges OTP et quotas expirés depuis plus de 24 heures, et les invitations expirées depuis 30 jours.'
    def handle(self, *args, **options):
        now = timezone.now()
        otp, _ = OTPChallenge.objects.filter(expire_le__lt=now - timedelta(days=1)).delete()
        quotas, _ = AuthQuota.objects.filter(fenetre__lt=now - timedelta(days=1)).delete()
        invitations, _ = InvitationSalon.objects.filter(expire_le__lt=now - timedelta(days=30)).delete()
        self.stdout.write(self.style.SUCCESS(f'Nettoyage : {otp} OTP, {quotas} quotas, {invitations} invitations.'))
