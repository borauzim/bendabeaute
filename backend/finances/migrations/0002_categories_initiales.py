from django.db import migrations


def seed(apps, schema_editor):
    Category = apps.get_model('finances', 'CategorieDepense')
    for name in ['Alcool / désinfectant', 'Coton', 'Peignes', 'Tondeuse', 'Lames à raser',
                 'Shampoing', 'Après-shampoing', 'Crèmes et huiles', 'Mèches et extensions',
                 'Serviettes et capes', 'Gants et consommables', 'Entretien du matériel',
                 'Loyer', 'Eau', 'Électricité', 'Internet et téléphone', 'Transport',
                 'Salaires et primes', 'Nettoyage', 'Publicité', 'Autres dépenses']:
        Category.objects.get_or_create(salon=None, nom=name)


class Migration(migrations.Migration):
    dependencies = [('finances', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
