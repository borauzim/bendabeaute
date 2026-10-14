"""Activation sur les contrôles OCR internes ; aucune preuve bancaire implicite."""
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.utils import timezone
from salons.models import Salon
from .logic import OFFRES, add_months, subscription_data, offer_for_amount, credit_amount
from .models import DemandePaiement
from .ocr import correct_beneficiary, reference_key


def activate_from_receipt(payment_id):
    with transaction.atomic():
        salon_id = DemandePaiement.objects.values_list('salon_id', flat=True).get(pk=payment_id)
        salon = Salon.objects.select_for_update().get(pk=salon_id)
        payment = DemandePaiement.objects.select_for_update().get(pk=payment_id)
        if payment.statut != 'EN_ATTENTE':
            return False
        analysis = payment.analyse
        checks = analysis.get('controles', {})
        required = {'reference', 'beneficiaire', 'montant', 'operateur', 'numero_destinataire',
                    'paiement_reussi', 'date', 'heure', 'transfert_sortant', 'capture_unique'}
        if (not payment.preuve or analysis.get('statut') != 'CONFORME'
                or analysis.get('format_capture') is not True
                or any(checks.get(key) is not True for key in required)
                or not correct_beneficiary(analysis.get('beneficiaire') or '')):
            return False
        try:
            currency = analysis.get('devise', 'CDF')
            if currency not in {'CDF', 'USD'} or currency != payment.devise:
                return False
            amount = Decimal(analysis.get('montant') or analysis.get(f'montant_{currency.lower()}') or '')
        except InvalidOperation:
            return False
        amount = credit_amount(amount)
        if amount is None:
            return False
        key = reference_key(payment.operateur, analysis.get('reference') or '')
        if not key or key != payment.reference_cle or DemandePaiement.objects.filter(reference_cle=key).exclude(pk=payment.pk).exists():
            return False
        return apply_credit(payment, salon, amount, currency=currency)


def apply_credit(payment, salon, amount, actor=None, currency='CDF'):
    """À appeler dans une transaction avec le salon et le paiement verrouillés."""
    now = timezone.now()
    field = f'montant_recu_{currency.lower()}'
    credits = list(DemandePaiement.objects.select_for_update().filter(
        salon=salon, devise=currency, statut='A_COMPLETER', utilise_le__isnull=True, **{f'{field}__gt': 0}).exclude(pk=payment.pk))
    total = amount + sum((getattr(row, field) for row in credits), Decimal('0'))
    detected_offer = offer_for_amount(total, currency)
    payment.devise = currency
    setattr(payment, field, amount)
    payment.traite_le = now
    payment.traite_par = actor
    if detected_offer is None:
        payment.statut = 'A_COMPLETER'
        remaining = str(Decimal(OFFRES['MENSUEL'][f'montant_{currency.lower()}']) - total)
        payment.analyse = {**payment.analyse, 'credit': 'VALIDE', 'devise': currency, 'cumul': str(total), 'reste': remaining,
                           f'cumul_{currency.lower()}': str(total), f'reste_{currency.lower()}': remaining}
        payment.save()
        return False
    salon.abonnement_jusqua = add_months(max(now, subscription_data(salon, now)['expire_le']), OFFRES[detected_offer]['mois'])
    salon.save(update_fields=['abonnement_jusqua'])
    payment.offre = detected_offer
    payment.montant_cdf = OFFRES[detected_offer]['montant_cdf']
    payment.statut = 'CONFIRME'
    payment.utilise_le = now
    payment.analyse = {**payment.analyse, 'activation': 'MANUELLE' if actor else 'AUTOMATIQUE_OCR',
                       'devise': currency, 'cumul': str(total), 'reste': '0',
                       f'cumul_{currency.lower()}': str(total), f'reste_{currency.lower()}': '0', 'mois_detectes': OFFRES[detected_offer]['mois'],
                       'transferts_utilises': [str(row.pk) for row in credits] + [str(payment.pk)]}
    payment.save()
    for row in credits:
        row.statut = 'CONFIRME'
        row.utilise_le = now
        row.analyse = {**row.analyse, 'activation': 'CONTRIBUTION', 'paiement_activation': str(payment.pk)}
        row.save(update_fields=['statut', 'utilise_le', 'analyse'])
    return True
