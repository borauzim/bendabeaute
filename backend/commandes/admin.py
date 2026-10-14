from django.contrib import admin
from .models import Commande


@admin.register(Commande)
class CommandeAdmin(admin.ModelAdmin):
    list_display = ['salon', 'client_nom', 'statut', 'date_creation']
    list_filter = ['statut']
    readonly_fields = [field.name for field in Commande._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
