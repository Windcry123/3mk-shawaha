import json
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import Exam, Lesson, Question, Subject


class Command(BaseCommand):
    help = 'Creates separate platform homework and exam assessments for every programming lesson.'

    def handle(self, *args, **options):
        source = Path(__file__).resolve().parents[2] / 'private_assets' / 'programming_curriculum_3d.html'
        html = source.read_text(encoding='utf-8')
        match = re.search(r'const UNITS = (\[.*?\]);\s*\n\s*const state', html, re.S)
        if not match:
            raise CommandError('Could not find programming curriculum data.')
        units_data = json.loads(match.group(1))
        subject = Subject.objects.filter(slug='programming').first()
        if not subject:
            raise CommandError('Programming subject has not been imported.')

        all_cards = [card for unit in units_data for lesson_data in unit['lessons'] for card in lesson_data.get('cards', [])]
        created = 0
        with transaction.atomic():
            for unit_index, unit_data in enumerate(units_data, 1):
                unit = subject.units.filter(order=unit_index).first()
                if not unit:
                    raise CommandError(f'Missing programming unit {unit_index}.')
                for lesson_index, data in enumerate(unit_data['lessons'], 1):
                    lesson = Lesson.objects.filter(unit=unit, order=lesson_index).first()
                    if not lesson:
                        raise CommandError(f'Missing lesson {unit_index}-{lesson_index}.')
                    cards = data.get('cards', [])
                    if len(cards) < 1 or len(all_cards) < 4:
                        raise CommandError(f'Not enough curriculum concepts to write questions for {lesson.title}.')
                    for kind, mcq_count, essay_count, duration in [('homework', 25, 5, 0), ('exam', 12, 3, 30)]:
                        title = f'{"واجب" if kind == "homework" else "امتحان"} البرمجة: {lesson.title}'
                        exam, _ = Exam.objects.get_or_create(
                            lesson=lesson, kind=kind, title=title,
                            defaults={'subject': subject, 'duration_minutes': duration, 'is_published': True,
                                      'allow_retake': True, 'instructions': 'أجب عن أسئلة الدرس ثم سلّم إجاباتك على المنصة.'})
                        exam.subject = subject
                        exam.duration_minutes = duration
                        exam.is_published = True
                        exam.allow_retake = True
                        exam.instructions = 'أجب عن أسئلة الدرس ثم سلّم إجاباتك على المنصة.'
                        exam.save()
                        # Preserve existing student attempts and only populate a new or empty assessment.
                        if exam.questions.exists():
                            continue
                        for i in range(mcq_count):
                            card = cards[i % len(cards)]
                            prompt_stems = ['ما الوصف الأدق لمفهوم', 'أي عبارة تشرح', 'ما المقصود بـ']
                            prompt = f'{prompt_stems[i % len(prompt_stems)]} «{card["term"]}»؟'
                            candidates = [card] + [other for other in all_cards if other['id'] != card['id']]
                            # Rotate distractors to keep the option order varied while retaining one correct answer.
                            offset = (i * 7 + unit_index * 3 + lesson_index) % (len(candidates) - 1)
                            selected = [candidates[0]] + [candidates[1 + ((offset + j) % (len(candidates) - 1))] for j in range(3)]
                            correct_index = (i * 3 + unit_index + lesson_index) % 4
                            correct_card = selected.pop(0)
                            selected.insert(correct_index, correct_card)
                            keys = ['a', 'b', 'c', 'd']
                            options_text = [card_item['backTitle'] for card_item in selected]
                            Question.objects.create(
                                exam=exam, question_type='mcq', prompt=prompt,
                                option_a=options_text[0], option_b=options_text[1],
                                option_c=options_text[2], option_d=options_text[3],
                                correct=keys[correct_index], points=1,
                                explanation=card['backDesc'],
                            )
                        for i in range(essay_count):
                            card = cards[(i * 2) % len(cards)]
                            section = data.get('sections', [])
                            heading = section[i % len(section)].get('heading', 'أفكار الدرس') if section else 'أفكار الدرس'
                            prompts = [
                                f'اشرح مفهوم «{card["term"]}»، واذكر أهميته أو استخدامه.',
                                f'قارن بين «{card["term"]}» ومفهوم آخر مرتبط به في الدرس.',
                                f'اكتب ملخصًا منظمًا عن «{heading}»، مع توضيح أهم النقاط.',
                                f'اذكر مثالًا يوضح «{card["term"]}» واشرح فكرته.',
                            ]
                            Question.objects.create(
                                exam=exam, question_type='written', prompt=prompts[i % len(prompts)], points=5,
                                answer_guide=f'{card["backDesc"]} وتُقبل الإجابة الصحيحة التي تشرح الفكرة وتذكر النقاط الأساسية المرتبطة بها.',
                            )
                        created += 1
        self.stdout.write(self.style.SUCCESS(f'Prepared separate homework and exam assessments for {created // 2} programming lessons.'))
