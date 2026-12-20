import json
import re
from pathlib import Path

from django.db import migrations


def import_programming_curriculum(apps, schema_editor):
    Subject = apps.get_model('portal', 'Subject')
    Unit = apps.get_model('portal', 'Unit')
    Lesson = apps.get_model('portal', 'Lesson')
    source = Path(__file__).resolve().parents[2] / 'code_artifact_optimized.html'
    if not source.is_file():
        raise RuntimeError(f'Programming curriculum source not found: {source}')
    html = source.read_text(encoding='utf-8-sig')
    match = re.search(r'const UNITS = (\[.*?\]);\s*\n\s*const state', html, re.S)
    if not match:
        raise RuntimeError('Could not find programming curriculum data in source HTML.')
    units_data = json.loads(match.group(1))

    subject, _ = Subject.objects.using(schema_editor.connection.alias).get_or_create(
        slug='programming',
        defaults={
            'name': 'البرمجة والذكاء الاصطناعي', 'icon': '⌘', 'accent': '#5d9079',
            'order': 4,
        },
    )
    subject.name = 'البرمجة والذكاء الاصطناعي'
    subject.price_egp = 20
    subject.description = 'منهج البرمجة والذكاء الاصطناعي مقسم إلى وحدات ودروس، مع تجربة شرح ثلاثية الأبعاد لكل درس.'
    subject.save(using=schema_editor.connection.alias, update_fields=['name', 'price_egp', 'description'])

    for unit_index, data in enumerate(units_data, 1):
        unit, _ = Unit.objects.using(schema_editor.connection.alias).get_or_create(
            subject_id=subject.pk, title=data['title'], defaults={'order': unit_index},
        )
        unit.order = unit_index
        unit.save(using=schema_editor.connection.alias, update_fields=['order'])
        for lesson_index, lesson_data in enumerate(data['lessons'], 1):
            pieces = [section['heading'] for section in lesson_data.get('sections', []) if section.get('heading')]
            pieces.extend(card['term'] + ': ' + card['backDesc'] for card in lesson_data.get('cards', []))
            Lesson.objects.using(schema_editor.connection.alias).update_or_create(
                unit_id=unit.pk,
                title=lesson_data['title'],
                defaults={'order': lesson_index, 'summary': '\n\n'.join(pieces)},
            )

    Unit.objects.using(schema_editor.connection.alias).filter(
        subject_id=subject.pk, title__startswith='وحدة تجريبية',
    ).delete()


class Migration(migrations.Migration):
    dependencies = [('portal', '0013_hide_history_source_notice')]

    operations = [migrations.RunPython(import_programming_curriculum, migrations.RunPython.noop)]
