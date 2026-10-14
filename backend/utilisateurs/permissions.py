from rest_framework.permissions import BasePermission

class EstProprietaire(BasePermission):
    message = 'Cet espace est réservé aux propriétaires.'
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and request.user.role == 'PROPRIETAIRE')

class EstCoiffeur(BasePermission):
    message = 'Cet espace est réservé aux coiffeurs.'
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and request.user.role == 'COIFFEUR')
