from django.db import migrations


def set_english_price(apps, schema_editor):
    Subject = apps.get_model('portal', 'Subject')
    Subject.objects.using(schema_editor.connection.alias).filter(slug='english').update(price_egp='25.00')


def reset_english_price(apps, schema_editor):
    Subject = apps.get_model('portal', 'Subject')
    Subject.objects.using(schema_editor.connection.alias).filter(slug='english').update(price_egp='0.00')


class Migration(migrations.Migration):
    dependencies = [('portal', '0016_normalize_programming_course_title')]

    operations = [migrations.RunPython(set_english_price, reset_english_price)]
