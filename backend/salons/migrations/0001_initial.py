import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='Salon', fields=[
            ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('nom', models.CharField(max_length=180)),
            ('slug', models.SlugField(max_length=180, unique=True)),
            ('logo', models.ImageField(blank=True, upload_to='salons/')),
            ('description', models.TextField(blank=True)),
            ('adresse', models.TextField(blank=True)),
            ('telephone', models.CharField(blank=True, max_length=30)),
            ('horaires', models.JSONField(blank=True, default=dict)),
            ('actif', models.BooleanField(default=True)),
            ('date_creation', models.DateTimeField(auto_now_add=True)),
            ('proprietaire', models.ForeignKey(limit_choices_to={'role': 'PROPRIETAIRE'}, on_delete=django.db.models.deletion.PROTECT, related_name='salons_possedes', to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name='MembreSalon', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('actif', models.BooleanField(default=True)),
            ('date_creation', models.DateTimeField(auto_now_add=True)),
            ('coiffeur', models.OneToOneField(limit_choices_to={'role': 'COIFFEUR'}, on_delete=django.db.models.deletion.PROTECT, related_name='appartenance_salon', to=settings.AUTH_USER_MODEL)),
            ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='equipe', to='salons.salon')),
        ]),
        migrations.CreateModel(name='InvitationSalon', fields=[
            ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('email', models.EmailField(max_length=254)),
            ('token_hash', models.CharField(max_length=64, unique=True)),
            ('expire_le', models.DateTimeField()),
            ('acceptee_le', models.DateTimeField(blank=True, null=True)),
            ('date_creation', models.DateTimeField(auto_now_add=True)),
            ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='invitations', to='salons.salon')),
        ]),
    ]
