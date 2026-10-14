# Migration initiale préparée avant toute application ; à vérifier avec makemigrations --check.
import uuid
from django.db import migrations, models
import django.db.models.functions.text

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name='Utilisateur',
            fields=[
                ('password', models.CharField(max_length=128, verbose_name='password')),
                ('last_login', models.DateTimeField(blank=True, null=True, verbose_name='last login')),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('email', models.EmailField(max_length=254, unique=True)),
                ('nom', models.CharField(blank=True, max_length=150)),
                ('prenom', models.CharField(blank=True, max_length=150)),
                ('telephone', models.CharField(blank=True, max_length=30)),
                ('photo', models.ImageField(blank=True, upload_to='profils/')),
                ('role', models.CharField(blank=True, choices=[('PROPRIETAIRE', 'Propriétaire'), ('COIFFEUR', 'Coiffeur')], default='', max_length=15)),
                ('is_active', models.BooleanField(default=True, verbose_name='actif')),
                ('date_creation', models.DateTimeField(auto_now_add=True)),
                ('google_sub', models.CharField(blank=True, max_length=255, null=True, unique=True)),
            ],
            options={'constraints': [
                models.UniqueConstraint(django.db.models.functions.text.Lower('email'), name='utilisateur_email_insensible_casse'),
                models.CheckConstraint(condition=models.Q(role__in=['', 'PROPRIETAIRE', 'COIFFEUR']), name='utilisateur_role_valide'),
            ]},
        ),
        migrations.CreateModel(name='OTPChallenge', fields=[
            ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('email', models.EmailField(db_index=True, max_length=254)),
            ('code_hash', models.CharField(max_length=64)),
            ('expire_le', models.DateTimeField()),
            ('tentatives', models.PositiveSmallIntegerField(default=0)),
            ('utilise_le', models.DateTimeField(blank=True, null=True)),
            ('date_creation', models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.CreateModel(name='AuthQuota', fields=[
            ('cle', models.CharField(max_length=64, primary_key=True, serialize=False)),
            ('fenetre', models.DateTimeField()),
            ('compteur', models.PositiveIntegerField(default=0)),
            ('derniere_demande', models.DateTimeField(null=True)),
        ]),
    ]
