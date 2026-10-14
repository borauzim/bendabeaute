from django.db import migrations

CATALOGUE = [('tresses-classiques', 'Tresses classiques', 'Tresses', 'Des tresses régulières pour un style intemporel.', '≋'), ('tresses-collees', 'Tresses collées', 'Tresses', 'Des lignes nettes et des tresses près du cuir chevelu.', '≋'), ('box-braids', 'Box braids', 'Tresses', 'Des tresses individuelles, à adapter à votre style.', '≋'), ('vanilles', 'Vanilles', 'Tresses', 'Des torsades souples pour vos cheveux.', '≋'), ('locks', 'Locks', 'Locks', 'Création et entretien de locks.', '⌁'), ('coupe-femme', 'Coupe femme', 'Coupes', 'Une coupe adaptée au style de votre cliente.', '✂'), ('coupe-homme', 'Coupe homme', 'Coupes', 'Une coupe et des finitions soignées.', '✂'), ('coupe-enfant', 'Coupe enfant', 'Coupes', 'Une coupe pour les plus jeunes.', '✂'), ('brushing', 'Brushing', 'Coiffage', 'Mise en forme et finition des cheveux.', '◌'), ('defrisage', 'Défrisage', 'Soins', 'Un service de défrisage professionnel.', '◇'), ('soins-capillaires', 'Soins capillaires', 'Soins', 'Un soin adapté aux besoins des cheveux.', '♡'), ('coloration', 'Coloration', 'Coloration', 'Une couleur et une finition personnalisées.', '◈')]


def seed_catalogue(apps, schema_editor):
    Coiffure = apps.get_model('services', 'Coiffure')
    for code, nom, categorie, description, symbole in CATALOGUE:
        Coiffure.objects.using(schema_editor.connection.alias).get_or_create(code=code, defaults={
            'nom': nom, 'categorie': categorie, 'description': description, 'symbole': symbole})


class Migration(migrations.Migration):
    dependencies = [('services', '0001_initial')]
    operations = [migrations.RunPython(seed_catalogue, migrations.RunPython.noop)]
