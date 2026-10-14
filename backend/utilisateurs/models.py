import uuid
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.core.exceptions import ValidationError

class UtilisateurManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError('Une adresse email est requise.')
        if password:
            raise ValueError('Benda Beauté utilise exclusivement une connexion sans mot de passe.')
        user = self.model(email=self.normalize_email(email).strip().lower(), **extra)
        user.set_unusable_password()
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault('is_staff', True)
        extra.setdefault('is_superuser', True)
        extra.setdefault('is_active', True)
        if not extra['is_staff'] or not extra['is_superuser'] or not extra['is_active']:
            raise ValueError('Un administrateur doit être actif, staff et superutilisateur.')
        if not email:
            raise ValueError('Une adresse email est requise.')
        user = self.model(email=self.normalize_email(email).strip().lower(), **extra)
        user.set_password(password)
        user.full_clean()
        user.save(using=self._db)
        return user

class Utilisateur(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        PROPRIETAIRE = 'PROPRIETAIRE', 'Propriétaire'
        COIFFEUR = 'COIFFEUR', 'Coiffeur'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    nom = models.CharField(max_length=150, blank=True)
    post_nom = models.CharField(max_length=150, blank=True)
    date_naissance = models.DateField(null=True, blank=True)
    telephones = models.JSONField(default=list, blank=True)
    prenom = models.CharField(max_length=150, blank=True)
    telephone = models.CharField(max_length=30, blank=True)
    photo = models.ImageField(upload_to='profils/', blank=True)
    role = models.CharField(max_length=15, choices=Role.choices, blank=True, default='')
    is_staff = models.BooleanField('administrateur', default=False)
    is_active = models.BooleanField('actif', default=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    google_sub = models.CharField(max_length=255, unique=True, null=True, blank=True)
    objects = UtilisateurManager()
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower('email'), name='utilisateur_email_insensible_casse'),
            models.CheckConstraint(condition=models.Q(role__in=['', 'PROPRIETAIRE', 'COIFFEUR']), name='utilisateur_role_valide'),
        ]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values_list('role', flat=True).first()
            if previous and previous != self.role:
                raise ValidationError('Le rôle choisi ne peut plus être modifié.')
        super().save(*args, **kwargs)

    @property
    def profil_complet(self):
        return bool(self.nom and self.post_nom and self.prenom and self.date_naissance
                    and self.telephones and self.photo)

    def __str__(self):
        return self.email

class OTPChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=64)
    expire_le = models.DateTimeField()
    tentatives = models.PositiveSmallIntegerField(default=0)
    utilise_le = models.DateTimeField(null=True, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)

class AuthQuota(models.Model):
    # Clefs HMAC : ni adresses email ni IP en clair dans les quotas.
    cle = models.CharField(max_length=64, primary_key=True)
    fenetre = models.DateTimeField()
    compteur = models.PositiveIntegerField(default=0)
    derniere_demande = models.DateTimeField(null=True)
