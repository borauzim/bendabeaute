from django.contrib import admin
from .models import Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(admin.ModelAdmin):
    list_display = ('email', 'nom', 'prenom', 'role', 'is_staff', 'is_superuser', 'is_active')
    list_filter = ('role', 'is_staff', 'is_superuser', 'is_active')
    search_fields = ('email', 'nom', 'post_nom', 'prenom')
    ordering = ('email',)
    readonly_fields = ('id', 'email', 'role', 'date_creation', 'last_login')
    fieldsets = (
        ('Compte', {'fields': ('id', 'email', 'role', 'is_active')}),
        ('Profil', {'fields': ('nom', 'post_nom', 'prenom', 'date_naissance', 'telephone', 'telephones')}),
        ('Permissions', {'fields': ('is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Historique', {'fields': ('date_creation', 'last_login')}),
    )
    filter_horizontal = ('groups', 'user_permissions')

    def has_add_permission(self, request):
        # Créer un compte administrateur avec createsuperuser, pas avec un mot de passe exposé dans ce formulaire.
        return False


admin.site.site_header = 'Administration Benda Beauté'
admin.site.site_title = 'Benda Beauté'
admin.site.index_title = 'Gestion des utilisateurs'
