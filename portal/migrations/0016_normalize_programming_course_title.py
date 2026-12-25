from django.db import migrations


def normalize_title(apps, schema_editor):
    Lesson = apps.get_model('portal', 'Lesson')
    Lesson.objects.filter(title='15. 3D المنهج كله').update(title='15 · 3D المنهج كله')


def restore_title(apps, schema_editor):
    Lesson = apps.get_model('portal', 'Lesson')
    Lesson.objects.filter(title='15 · 3D المنهج كله').update(title='15. 3D المنهج كله')


class Migration(migrations.Migration):
    dependencies = [('portal', '0015_post_subject')]
    operations = [migrations.RunPython(normalize_title, restore_title)]
