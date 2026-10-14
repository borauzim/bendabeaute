import uuid
from django.conf import settings
from django.db import models


class Commande(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    salon = models.ForeignKey('salons.Salon', on_delete=models.CASCADE, related_name='commandes')
    coiffeur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='commandes_attribuees', limit_choices_to={'role': 'COIFFEUR'})
    cle_operation = models.UUIDField()
    client_nom = models.CharField(max_length=120)
    client_telephone = models.CharField(max_length=30)
    note = models.CharField(max_length=500, blank=True)
    lignes = models.JSONField()
    total_cdf = models.DecimalField(max_digits=20, decimal_places=2)
    total_usd = models.DecimalField(max_digits=20, decimal_places=2)
    taux_change = models.DecimalField(max_digits=12, decimal_places=4)
    statut = models.CharField(max_length=12, choices=[('EN_ATTENTE', 'Reçue'), ('EN_COURS', 'En cours'), ('TERMINEE', 'Terminée'), ('REFUSEE', 'Refusée'), ('ANNULEE', 'Annulée')], default='EN_ATTENTE')
    revision = models.PositiveIntegerField(default=1)
    date_creation = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_creation', '-pk']
        constraints = [models.UniqueConstraint(fields=['salon', 'cle_operation'], name='commande_operation_unique_salon')]
        indexes = [models.Index(fields=['salon', 'statut', '-date_creation'])]
