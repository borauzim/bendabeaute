import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

class Salon(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    proprietaire = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='salons_possedes', limit_choices_to={'role': 'PROPRIETAIRE'})
    nom = models.CharField(max_length=180)
    configuration_terminee = models.BooleanField(default=True)
    etape_configuration = models.PositiveSmallIntegerField(default=0)
    devise = models.CharField(max_length=3, choices=[('CDF', 'Franc congolais'), ('USD', 'Dollar américain'), ('EUR', 'Euro')], default='CDF')
    taux_usd_cdf = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    taux_modifie_le = models.DateTimeField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    code_nonce = models.UUIDField(default=uuid.uuid4, editable=False)
    code_hash = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    slug = models.SlugField(max_length=180, unique=True)
    logo = models.ImageField(upload_to='salons/', blank=True)
    description = models.TextField(blank=True)
    adresse = models.TextField(blank=True)
    telephone = models.CharField(max_length=30, blank=True)
    horaires = models.JSONField(default=dict, blank=True)
    actif = models.BooleanField(default=True)
    commandes_activees = models.BooleanField(default=False)
    essai_debut = models.DateTimeField(default=timezone.now, editable=False)
    essai_eligible = models.BooleanField(default=True, editable=False)
    abonnement_jusqua = models.DateTimeField(null=True, blank=True, editable=False)
    abonnement_suspendu_admin = models.BooleanField(default=False, editable=False)
    abonnement_suspension_motif = models.CharField(max_length=500, blank=True, editable=False)
    abonnement_suspension_le = models.DateTimeField(null=True, blank=True, editable=False)
    abonnement_suspension_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='suspensions_abonnements_salon', editable=False)
    date_creation = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.proprietaire_id and self.proprietaire.role != 'PROPRIETAIRE':
            raise ValidationError({'proprietaire': 'Le salon doit appartenir à un propriétaire.'})
        if not isinstance(self.horaires, dict):
            raise ValidationError({'horaires': 'Les horaires doivent être un objet JSON.'})
        if self.taux_usd_cdf is not None and self.taux_usd_cdf <= 0:
            raise ValidationError({'taux_usd_cdf': 'Le taux doit être supérieur à zéro.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return f'/salon/{self.slug}'

    def __str__(self):
        return self.nom

class MembreSalon(models.Model):
    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name='equipe')
    coiffeur = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='appartenance_salon', limit_choices_to={'role': 'COIFFEUR'})
    actif = models.BooleanField(default=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.coiffeur_id and self.coiffeur.role != 'COIFFEUR':
            raise ValidationError({'coiffeur': 'Seul un coiffeur peut rejoindre une équipe.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

class InvitationSalon(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name='invitations')
    email = models.EmailField()
    token_hash = models.CharField(max_length=64, unique=True)
    expire_le = models.DateTimeField()
    acceptee_le = models.DateTimeField(null=True, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)


class DemandeAdhesion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name='demandes_adhesion')
    coiffeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='demandes_adhesion')
    statut = models.CharField(max_length=12, choices=[('EN_ATTENTE', 'En attente'), ('ACCEPTEE', 'Acceptée'), ('REFUSEE', 'Refusée'), ('ANNULEE', 'Annulée')], default='EN_ATTENTE')
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['salon', 'coiffeur'], name='demande_unique_salon_coiffeur')]
        ordering = ['-date_creation']
