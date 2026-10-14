from django.contrib import admin, messages
from django.db import transaction, IntegrityError
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from django.urls import reverse
from salons.models import Salon
from .models import DemandePaiement
from .logic import add_months, subscription_data, OFFRES, credit_amount
from .ocr import reference_key, correct_beneficiary
from .activation import apply_credit


def confirm_payment(payment_id, user):
    with transaction.atomic():
        salon_id = DemandePaiement.objects.values_list('salon_id', flat=True).get(pk=payment_id)
        salon = Salon.objects.select_for_update().get(pk=salon_id)
        payment = DemandePaiement.objects.select_for_update().get(pk=payment_id)
        if payment.statut != 'EN_ATTENTE':
            return False
        if not (user.is_active and user.is_staff and user.has_perm('abonnements.change_demandepaiement')):
            raise ValidationError('Seul un administrateur autorisé peut confirmer les paiements.')
        if payment.preuve:
            if not payment.reference_verifiee or not correct_beneficiary(payment.beneficiaire_verifie):
                raise ValidationError('Vérifiez le transfert reçu et renseignez la référence et le bénéficiaire MAPENDO FRANCIS.')
            amount = credit_amount(payment.montant_verifie_usd if payment.devise == 'USD' else payment.montant_verifie_cdf)
            if amount is None:
                raise ValidationError('Renseignez le montant réellement envoyé, supérieur à zéro.')
            if payment.montant_verifie_usd is not None and payment.montant_verifie_cdf is not None:
                raise ValidationError('Renseignez uniquement le montant vérifié dans la devise du reçu.')
            key = reference_key(payment.operateur, payment.reference_verifiee)
            if not key:
                raise ValidationError('La référence vérifiée est invalide.')
            if DemandePaiement.objects.filter(reference_cle=key).exclude(pk=payment.pk).exists():
                raise ValidationError('Ce transfert a déjà été utilisé pour un autre paiement.')
            payment.reference_cle = key
            payment.reference = payment.reference_verifiee.strip()
            return apply_credit(payment, salon, amount, actor=user, currency=payment.devise)
        now = timezone.now()
        end = subscription_data(salon, now)['expire_le']
        salon.abonnement_jusqua = add_months(max(now, end), OFFRES[payment.offre]['mois'])
        salon.save(update_fields=['abonnement_jusqua'])
        payment.statut = 'CONFIRME'
        payment.traite_le = now
        payment.traite_par = user
        payment.save(update_fields=['statut', 'traite_le', 'traite_par', 'reference_cle', 'reference', 'offre', 'montant_cdf'])
        return True


@admin.register(DemandePaiement)
class PaiementAdmin(admin.ModelAdmin):
    list_display = ['salon', 'offre', 'operateur', 'reference', 'devise', 'montant_recu_cdf', 'montant_recu_usd', 'analyse_statut', 'statut', 'date_creation']
    list_filter = ['statut', 'offre', 'operateur', 'analyse_statut']
    search_fields = ['salon__nom', 'reference']
    readonly_fields = ['salon', 'reference', 'montant_cdf', 'statut', 'date_creation', 'traite_le', 'traite_par',
                       'offre', 'operateur', 'preuve_hash', 'reference_cle', 'analyse', 'analyse_statut', 'capture', 'montant_recu_cdf', 'montant_recu_usd', 'devise', 'utilise_le']
    exclude = ['preuve']
    actions = ['confirmer', 'refuser']

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='Capture privée')
    def capture(self, obj):
        if not obj.preuve:
            return 'Aucune capture (ancienne demande)'
        url = reverse('abonnements:preuve', args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener">Voir la capture</a><br><img src="{}" style="max-width:400px;max-height:600px" alt="Capture de paiement">', url, url)

    def get_readonly_fields(self, request, obj=None):
        fields = list(self.readonly_fields)
        if obj and obj.statut != 'EN_ATTENTE':
            fields += ['reference_verifiee', 'montant_verifie_cdf', 'montant_verifie_usd', 'beneficiaire_verifie']
        return fields

    @admin.action(description='Confirmer les transferts vérifiés et activer l’offre choisie')
    def confirmer(self, request, queryset):
        count = 0
        for pk in queryset.values_list('pk', flat=True):
            try:
                count += confirm_payment(pk, request.user)
            except (ValidationError, IntegrityError) as error:
                self.message_user(request, str(error), messages.ERROR)
        self.message_user(request, f'{count} abonnement(s) activé(s).', messages.SUCCESS)

    @admin.action(description='Refuser les paiements non vérifiés')
    def refuser(self, request, queryset):
        for payment in queryset.filter(statut='EN_ATTENTE'):
            payment.analyse = {**payment.analyse, 'raisons_refus': payment.analyse.get('raisons_refus') or ['Le transfert n’a pas pu être validé par l’administration. Vérifiez le bénéficiaire, le numéro et les informations de paiement.']}
            DemandePaiement.objects.filter(pk=payment.pk, statut='EN_ATTENTE').update(statut='REFUSE', traite_le=timezone.now(), traite_par=request.user, analyse=payment.analyse)
