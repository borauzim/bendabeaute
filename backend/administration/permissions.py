from rest_framework.permissions import BasePermission


class EstSuperAdministrateur(BasePermission):
    message = 'Accès réservé à l’administrateur principal de Benda Beauté.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user.is_authenticated and user.is_active and user.is_staff and user.is_superuser)
