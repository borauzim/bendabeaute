from django.contrib import admin
from .models import CategorieDepense, MouvementFinancier


@admin.register(CategorieDepense)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ['nom', 'salon', 'actif']
    list_filter = ['actif']
    search_fields = ['nom', 'salon__nom']


@admin.register(MouvementFinancier)
class MouvementAdmin(admin.ModelAdmin):
    list_display = ['date', 'salon', 'type', 'libelle', 'montant', 'devise', 'annule']
    list_filter = ['type', 'devise', 'annule']
    search_fields = ['libelle', 'salon__nom']
    readonly_fields = [field.name for field in MouvementFinancier._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
