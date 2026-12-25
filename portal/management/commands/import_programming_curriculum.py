import json
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max

from portal.models import Lesson, Subject, Unit


class Command(BaseCommand):
    help = 'Imports programming units and lessons from the prepared interactive HTML curriculum.'

    def add_arguments(self, parser):
        parser.add_argument('--source', default=str(Path(__file__).resolve().parents[3] / 'code_artifact_optimized.html'))

    def handle(self, *args, **options):
        source = Path(options['source'])
        if not source.exists():
            raise CommandError(f'Curriculum file not found: {source}')
        html = source.read_text(encoding='utf-8-sig')
        match = re.search(r'const UNITS = (\[.*?\]);\s*\n\s*const state', html, re.S)
        if not match:
            raise CommandError('Could not find the UNITS curriculum data in the HTML file.')
        units_data = json.loads(match.group(1))
        subject, _ = Subject.objects.get_or_create(slug='programming', defaults={
            'name': 'البرمجة والذكاء الاصطناعي', 'icon': '⌘', 'accent': '#5d9079',
            'order': 4, 'description': 'شرح ومراجعة تفاعلية لدروس البرمجة والذكاء الاصطناعي.',
        })
        subject.description = 'منهج البرمجة والذكاء الاصطناعي مقسم إلى وحدات ودروس، مع تجربة شرح ثلاثية الأبعاد لكل درس.'
        subject.price_egp = 20
        subject.save(update_fields=['description', 'price_egp'])
        imported = 0
        for unit_index, data in enumerate(units_data, 1):
            title = data['title']
            unit, _ = Unit.objects.get_or_create(subject=subject, title=title, defaults={'order': unit_index})
            unit.order = unit_index
            unit.save(update_fields=['order'])
            for lesson_index, lesson_data in enumerate(data['lessons'], 1):
                pieces = [f"{section.get('heading', '')}" for section in lesson_data.get('sections', []) if section.get('heading')]
                pieces.extend(card['term'] + ': ' + card['backDesc'] for card in lesson_data.get('cards', []))
                summary = '\n\n'.join(pieces)
                lesson, _ = Lesson.objects.update_or_create(unit=unit, title=lesson_data['title'], defaults={'order': lesson_index, 'summary': summary})
                imported += 1
        final_unit = Unit.objects.filter(subject=subject).order_by('-order').first()
        if final_unit:
            Lesson.objects.filter(unit=final_unit, title__icontains='3D المنهج كله').exclude(title='15 · 3D المنهج كله').update(title='15 · 3D المنهج كله')
            Lesson.objects.update_or_create(
                unit=final_unit,
                title='15 · 3D المنهج كله',
                defaults={
                    'order': (final_unit.lessons.exclude(title__icontains='3D المنهج كله').aggregate(max_order=Max('order'))['max_order'] or 0) + 1,
                    'summary': 'افتح تجربة ثلاثية الأبعاد تفاعلية تشمل منهج البرمجة والذكاء الاصطناعي كاملًا.',
                },
            )
            imported += 1
        # Remove only the seeded placeholder unit after the real curriculum is present.
        Unit.objects.filter(subject=subject, title__startswith='وحدة تجريبية').delete()
        self.stdout.write(self.style.SUCCESS(f'Imported {len(units_data)} units and {imported} programming lessons.'))
