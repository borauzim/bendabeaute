import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class CategorieDepense(models.Model):
    salon = models.ForeignKey('salons.Salon', null=True, blank=True, on_delete=models.CASCADE, related_name='categories_depenses')
    nom = models.CharField(max_length=80)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ['nom']
        constraints = [models.UniqueConstraint(fields=['salon', 'nom'], name='categorie_depense_unique_salon')]

    def __str__(self):
        return self.nom


class MouvementFinancier(models.Model):
    class Type(models.TextChoices):
        DEPENSE = 'DEPENSE', 'Dépense'
        RECETTE = 'RECETTE', 'Vente / recette'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    salon = models.ForeignKey('salons.Salon', on_delete=models.CASCADE, related_name='mouvements')
    type = models.CharField(max_length=7, choices=Type.choices)
    libelle = models.CharField(max_length=180)
    montant = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    devise = models.CharField(max_length=3, choices=[('CDF', 'Franc congolais'), ('USD', 'Dollar américain')])
    taux_change = models.DecimalField(max_digits=12, decimal_places=4)
    montant_cdf = models.DecimalField(max_digits=20, decimal_places=2)
    montant_usd = models.DecimalField(max_digits=20, decimal_places=2)
    date = models.DateField()
    categorie = models.ForeignKey(CategorieDepense, null=True, blank=True, on_delete=models.SET_NULL, related_name='mouvements')
    prestation = models.ForeignKey('services.PrestationSalon', null=True, blank=True, on_delete=models.SET_NULL, related_name='ventes')
    coiffeur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='ventes_salon')
    quantite = models.PositiveSmallIntegerField(default=1)
    mode_paiement = models.CharField(max_length=12, choices=[('ESPECES', 'Espèces'), ('MOBILE_MONEY', 'Mobile money'), ('BANQUE', 'Banque')], default='ESPECES')
    note = models.TextField(blank=True)
    annule = models.BooleanField(default=False)
    motif_annulation = models.CharField(max_length=300, blank=True)
    annule_le = models.DateTimeField(null=True, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)
    revision = models.PositiveIntegerField(default=1)
    historique = models.JSONField(default=list, blank=True)
    cle_operation = models.UUIDField(default=uuid.uuid4)

    class Meta:
        ordering = ['-date', '-cree_le']
        indexes = [models.Index(fields=['salon', 'date', 'type'])]
        constraints = [
            models.UniqueConstraint(fields=['salon', 'cle_operation'], name='mouvement_operation_unique'),
            models.CheckConstraint(condition=models.Q(montant__gt=0), name='mouvement_montant_positif'),
            models.CheckConstraint(condition=models.Q(taux_change__gt=0), name='mouvement_taux_positif'),
            models.CheckConstraint(condition=models.Q(quantite__gt=0), name='mouvement_quantite_positive'),
        ]

    def __str__(self):
        return self.libelle
