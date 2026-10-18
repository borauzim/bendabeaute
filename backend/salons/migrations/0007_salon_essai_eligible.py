from django.db import migrations, models


def grant_trial_to_first_salon(apps, schema_editor):
    Salon = apps.get_model('salons', 'Salon')
    database = schema_editor.connection.alias
    owners = set()
    for salon in Salon.objects.using(database).order_by('proprietaire_id', 'date_creation', 'pk'):
        eligible = salon.proprietaire_id not in owners
        owners.add(salon.proprietaire_id)
        if salon.essai_eligible != eligible:
            Salon.objects.using(database).filter(pk=salon.pk).update(essai_eligible=eligible)


class Migration(migrations.Migration):
    dependencies = [('salons', '0006_salon_abonnement_suspendu_admin_and_more')]
    operations = [
        migrations.AddField(
            model_name='salon',
            name='essai_eligible',
            field=models.BooleanField(default=True, editable=False),
        ),
        migrations.RunPython(grant_trial_to_first_salon, migrations.RunPython.noop),
    ]
