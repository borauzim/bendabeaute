import uuid
from django.conf import settings
from django.db import models
from .logic import OFFRES, OPERATEURS
from .storage import PrivatePaymentStorage

private_payment_storage = PrivatePaymentStorage()


class DemandePaiement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    salon = models.ForeignKey('salons.Salon', on_delete=models.CASCADE, related_name='paiements_abonnement')
    reference = models.CharField(max_length=120, blank=True)
    reference_cle = models.CharField(max_length=150, null=True, blank=True, unique=True, editable=False)
    offre = models.CharField(max_length=8, choices=[(key, value['nom']) for key, value in OFFRES.items()], default='MENSUEL', editable=False)
    operateur = models.CharField(max_length=8, choices=[(key, value['nom']) for key, value in OPERATEURS.items()], blank=True, editable=False)
    preuve = models.ImageField(storage=private_payment_storage, upload_to='preuves/', blank=True, editable=False)
    preuve_hash = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)
    analyse_statut = models.CharField(max_length=16, default='INDISPONIBLE', editable=False)
    analyse = models.JSONField(default=dict, blank=True, editable=False)
    reference_verifiee = models.CharField(max_length=120, blank=True)
    montant_verifie_cdf = models.PositiveIntegerField(null=True, blank=True)
    montant_verifie_usd = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    beneficiaire_verifie = models.CharField(max_length=120, blank=True)
    montant_cdf = models.PositiveIntegerField(default=10000, editable=False)
    montant_recu_cdf = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True, editable=False)
    montant_recu_usd = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True, editable=False)
    devise = models.CharField(max_length=3, choices=[('CDF', 'CDF'), ('USD', 'USD')], default='CDF', editable=False)
    utilise_le = models.DateTimeField(null=True, blank=True, editable=False)
    statut = models.CharField(max_length=12, choices=[('EN_ATTENTE', 'À vérifier'), ('A_COMPLETER', 'À compléter'), ('CONFIRME', 'Confirmé'), ('REFUSE', 'Refusé')], default='EN_ATTENTE')
    date_creation = models.DateTimeField(auto_now_add=True)
    traite_le = models.DateTimeField(null=True, blank=True, editable=False)
    traite_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False)

    class Meta:
        ordering = ['-date_creation']
        constraints = [models.UniqueConstraint(fields=['salon', 'reference'], condition=~models.Q(reference=''), name='paiement_reference_unique_salon')]

    def __str__(self):
        return f'{self.salon} · {self.reference}'
