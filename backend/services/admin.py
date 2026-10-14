from django.contrib import admin
from django.utils.html import format_html
from .models import Coiffure, PrestationSalon


@admin.register(Coiffure)
class CoiffureAdmin(admin.ModelAdmin):
    list_display = ('nom', 'photo_preview', 'categorie', 'public', 'photo_generee', 'actif')
    list_filter = ('categorie', 'public', 'photo_generee', 'actif')
    search_fields = ('nom', 'code')
    prepopulated_fields = {'code': ('nom',)}
    readonly_fields = ('photo_preview',)

    @admin.display(description='Photo')
    def photo_preview(self, obj):
        if not obj.photo:
            return 'Sans photo'
        return format_html('<img src="/api/services/coiffures/{}/photo/" alt="{}" width="72" height="72" loading="lazy" style="object-fit:cover;border-radius:8px">', obj.pk, obj.nom)


@admin.register(PrestationSalon)
class PrestationSalonAdmin(admin.ModelAdmin):
    list_display = ('salon', 'coiffure', 'prix', 'devise_prix', 'actif')
    list_filter = ('actif', 'salon')
