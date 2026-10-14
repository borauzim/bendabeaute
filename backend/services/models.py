from decimal import Decimal
from django.core.validators import MinValueValidator
from django.db import models


class Coiffure(models.Model):
    code = models.SlugField(max_length=120, unique=True)
    nom = models.CharField(max_length=100)
    categorie = models.CharField(max_length=40)
    description = models.CharField(max_length=240, blank=True)
    symbole = models.CharField(max_length=8, default='✂')
    public = models.CharField(max_length=16, choices=[('FEMME_ADULTE', 'Femmes adultes'), ('FILLE', 'Filles'), ('HOMME_ADULTE', 'Hommes adultes'), ('GARCON', 'Garçons')], blank=True, default='')
    photo = models.ImageField(upload_to='catalogue/coiffures/', max_length=180, blank=True)
    photo_generee = models.BooleanField(default=False)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ['categorie', 'nom']

    def __str__(self):
        return self.nom


class PrestationSalon(models.Model):
    salon = models.ForeignKey('salons.Salon', on_delete=models.CASCADE, related_name='prestations')
    coiffure = models.ForeignKey(Coiffure, on_delete=models.PROTECT)
    prix = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal('0'))])
    devise_prix = models.CharField(max_length=3, choices=[('CDF', 'Franc congolais'), ('USD', 'Dollar américain'), ('EUR', 'Euro')], default='CDF')
    actif = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['salon', 'coiffure'], name='prestation_unique_par_salon')]
        ordering = ['coiffure__categorie', 'coiffure__nom']
