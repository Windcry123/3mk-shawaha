from django.db import migrations


def deactivate_source_notice(apps, schema_editor):
    Announcement = apps.get_model('portal', 'Announcement')
    Announcement.objects.filter(title='تنبيه حول مصادر المنهج').update(is_active=False)


class Migration(migrations.Migration):

    dependencies = [
        ('portal', '0012_teammembership'),
    ]

    operations = [
        migrations.RunPython(deactivate_source_notice, migrations.RunPython.noop),
    ]
