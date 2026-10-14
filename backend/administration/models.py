import uuid
from django.conf import settings
from django.db import models


class DepensePlateforme(models.Model):
    class Categorie(models.TextChoices):
        HEBERGEMENT = 'HEBERGEMENT', 'Hébergement'
        PUBLICITE = 'PUBLICITE', 'Publicité'
        DOMAINE = 'DOMAINE', 'Nom de domaine'
        LOGICIELS = 'LOGICIELS', 'Logiciels et services'
        PERSONNEL = 'PERSONNEL', 'Personnel et prestataires'
        BANCAIRE = 'BANCAIRE', 'Frais financiers'
        MATERIEL = 'MATERIEL', 'Matériel'
        AUTRE = 'AUTRE', 'Autre'

    class Devise(models.TextChoices):
        CDF = 'CDF', 'Franc congolais'
        USD = 'USD', 'Dollar américain'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    categorie = models.CharField(max_length=20, choices=Categorie.choices, db_index=True)
    libelle = models.CharField(max_length=180)
    fournisseur = models.CharField(max_length=180, blank=True)
    montant = models.DecimalField(max_digits=18, decimal_places=2)
    devise = models.CharField(max_length=3, choices=Devise.choices)
    recurrente = models.BooleanField(default=False)
    note = models.CharField(max_length=500, blank=True)
    archivee = models.BooleanField(default=False, db_index=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='depenses_plateforme_creees')
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-cree_le']
        indexes = [models.Index(fields=['archivee', 'date', 'categorie'])]

    def __str__(self):
        return f'{self.libelle} · {self.montant} {self.devise}'


class ActionAdministrateur(models.Model):
    class Type(models.TextChoices):
        ABONNEMENT_SUSPENDU = 'ABONNEMENT_SUSPENDU', 'Abonnement suspendu'
        ABONNEMENT_RETABLI = 'ABONNEMENT_RETABLI', 'Abonnement rétabli'
        ACCES_ACCORDE = 'ACCES_ACCORDE', 'Accès accordé'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    type_action = models.CharField(max_length=32, choices=Type.choices, db_index=True)
    salon = models.ForeignKey('salons.Salon', on_delete=models.PROTECT, related_name='actions_administrateur')
    administrateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='actions_plateforme')
    motif = models.CharField(max_length=500)
    echeance_avant = models.DateTimeField(null=True, blank=True)
    echeance_apres = models.DateTimeField(null=True, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-date_creation']

    def __str__(self):
        return f'{self.get_type_action_display()} · {self.salon.nom}'
