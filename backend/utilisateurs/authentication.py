from django.contrib.auth.backends import BaseBackend, ModelBackend
from .models import Utilisateur

class PasswordlessBackend(BaseBackend):
    def authenticate(self, request, **kwargs):
        return None

    def get_user(self, user_id):
        return Utilisateur.objects.filter(pk=user_id, is_active=True).first()


class AdministratorBackend(ModelBackend):
    """Les mots de passe sont réservés aux comptes d’administration."""
    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and user.is_staff
