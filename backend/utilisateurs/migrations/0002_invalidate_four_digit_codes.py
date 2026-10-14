from django.db import migrations
from django.utils import timezone


def invalidate_old_codes(apps, schema_editor):
    Challenge = apps.get_model('utilisateurs', 'OTPChallenge')
    Challenge.objects.using(schema_editor.connection.alias).filter(utilise_le__isnull=True).update(utilise_le=timezone.now())


class Migration(migrations.Migration):
    dependencies = [('utilisateurs', '0001_initial')]
    operations = [migrations.RunPython(invalidate_old_codes, migrations.RunPython.noop)]
