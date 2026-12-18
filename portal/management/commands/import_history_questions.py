import re
from pathlib import Path

import pymupdf
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import Exam, Lesson, Question


LABELS = {'أ': 'a', 'ب': 'b', 'ج': 'c', 'د': 'd'}


def _option_key(span):
    text = span['text'].strip()
    x0 = span['bbox'][0]
    if text == 'أ' and x0 > 490:
        return 'a'
    if text == 'ج' and x0 > 490:
        return 'c'
    if text == 'ب' and 254 <= x0 <= 258:
        return 'b'
    if text == 'د' and 257 <= x0 <= 263:
        return 'd'
    return None


def _page_lines(page):
    rows = []
    words = sorted(page.get_text('words'), key=lambda item: (item[1], item[0]))
    for word in words:
        x0, y0, x1, y1, text = word[:5]
        if not text.strip():
            continue
        row = rows[-1] if rows and abs(rows[-1]['y'] - y0) <= 2.4 else None
        if row is None:
            row = {'y': y0, 'words': []}
            rows.append(row)
        row['words'].append((x0, y0, x1, y1, text))

    lines = []
    for row in rows:
        words = sorted(row['words'], key=lambda item: item[0], reverse=True)
        spans = [{'text': word[4], 'bbox': word[:4]} for word in words]
        text = ' '.join(span['text'] for span in spans).strip()
        lines.append({
            'y': min(word[1] for word in words),
            'x0': min(word[0] for word in words),
            'x1': max(word[2] for word in words),
            'text': text,
            'spans': spans,
        })
    return sorted(lines, key=lambda item: item['y'])


def _clean_text(value):
    value = re.sub(r'\s+', ' ', value).strip()
    value = re.sub(r'[٠-٩]{2,}', lambda match: match.group(0)[::-1], value)
    value = re.sub(r'(?<!\S)([وفبكل])\s+(ال)', r'\1\2', value)
    value = re.sub(r'([ء-ي])\s+([ًٌٍَُِّْ])', r'\1\2', value)
    value = re.sub(r'([٠-٩])\s+°', r'\1°', value)
    value = re.sub(r'\s+([،؛:.؟])', r'\1', value)
    for extracted, corrected in {
        'القتصادية': 'الاقتصادية', 'الختصاص': 'الاختصاص', 'الحتلال': 'الاحتلال',
        'الستمرار': 'الاستمرار', 'الستراتيجي': 'الاستراتيجي', 'النتخابات': 'الانتخابات',
        'الستقرار': 'الاستقرار', 'الستقالل': 'الاستقلال', 'الدارة': 'الإدارة',
        'التحاد': 'الاتحاد', 'النتقال': 'الانتقال', 'السكندرية': 'الإسكندرية',
        'الاستراتيجي': 'الاستراتيجي', 'العتماد': 'الاعتماد', 'التصال': 'الاتصال',
        'استقالل': 'استقلال', 'عاد إلى': 'عادة إلى',
        'عالقات': 'علاقات', 'وّضح': 'وضّح', 'بّين': 'بيّن', 'عّرف': 'عرّف', 'حّلل': 'حلّل',
        'شرًقا': 'شرقاً', 'شر ًقا': 'شرقاً',
        'شما وُرسم': 'شمالاً ورُسم', 'شما و رسم': 'شمالاً ورسم', 'شما ؟': 'شمالاً؟',
        'مي بحرًيا': 'ميلاً بحريًا', 'مي برًيا': 'ميلاً بريًا',
        'بدائرة ٢٢°': 'بدائرة عرض ٢٢°', 'كيلومتًرا': 'كيلومترًا',
    }.items():
        value = value.replace(extracted, corrected)
    value = value.replace('األ', 'الأ').replace('اإل', 'الإ')
    value = value.replace('شعًبا', 'شعبًا').replace('بال شعب', 'بلا شعب')
    value = re.sub(r'\(\s+', '(', value)
    value = re.sub(r'\s+\)', ')', value)
    return value


def _question_blocks(page):
    """Read the selectable text and layout from the supplied, text-based PDFs."""
    lines = _page_lines(page)
    anchors = []
    for line in lines:
        if line['y'] < 110:
            continue
        match = re.match(r'^\s*([0-9]{2})(.*)$', line['text'])
        if not match:
            continue
        suffix = match.group(2).strip()
        # Questions are numbered in Latin digits and right-aligned in the right column.
        if not ((suffix and line['x0'] > 180) or (not suffix and line['x0'] > 520)):
            continue
        number = int(match.group(1))
        nearby = [candidate for candidate in lines
                  if abs(candidate['y'] - line['y']) <= 7
                  and candidate['x0'] > 40
                  and not re.match(r'^[0-9]{2}$', candidate['text'])
                  and not any(_option_key(span) for span in candidate['spans'])]
        if suffix:
            # The prompt can continue in another text block on the same visual line.
            continuation = [candidate['text'].lstrip(' .:؟\u200f\u200e')
                            for candidate in sorted(nearby, key=lambda item: item['x0'], reverse=True)
                            if candidate is not line]
            prompt = ' '.join([suffix, *continuation]).strip()
            y = line['y']
        else:
            prompt = ' '.join(candidate['text'].lstrip(' .:؟\u200f\u200e')
                              for candidate in sorted(nearby, key=lambda item: item['x0'], reverse=True))
            y = min([line['y'], *(candidate['y'] for candidate in nearby)])
        prompt = re.sub(r'^\s*[0-9]{2}', '', prompt).lstrip(' .:؟\u200f\u200e')
        anchors.append({'number': number, 'y': y, 'prompt': _clean_text(prompt)})

    # A few prompts use one text block for the number and another for the wording.
    by_number = {anchor['number']: anchor for anchor in anchors}
    anchors = sorted(by_number.values(), key=lambda item: item['y'])

    for index, anchor in enumerate(anchors):
        end_y = anchors[index + 1]['y'] - 4 if index + 1 < len(anchors) else page.rect.height
        options = {}
        for line in lines:
            if not anchor['y'] + 10 < line['y'] < end_y:
                continue
            for span in line['spans']:
                key = _option_key(span)
                if not key:
                    continue
                right_column = key in ('a', 'c')
                marker_x = span['bbox'][0]
                value_parts = [part['text'].strip() for part in line['spans']
                               if part is not span and part['text'].strip()
                               and not _option_key(part)
                               and (marker_x > part['bbox'][0] > 265 if right_column
                                    else marker_x > part['bbox'][0] > 40)]
                value = ' '.join(value_parts)
                value = re.sub(r'^[)）.:\s]+', '', value)
                if not value:
                    # In this PDF the option marker and its Arabic text are separate text blocks.
                    candidates = [candidate for candidate in lines
                                  if abs(candidate['y'] - line['y']) < 2
                                  and not any(_option_key(part) for part in candidate['spans'])
                                  and (265 < candidate['x0'] < 520 if right_column
                                       else 40 < candidate['x0'] < 260)]
                    if candidates:
                        value = min(candidates, key=lambda item: abs(item['y'] - line['y']))['text']
                options[key] = _clean_text(value)
        anchor['options'] = options
    return anchors


def _validate_page(page, *, choice_count, mcq):
    questions = _question_blocks(page)
    if len(questions) != choice_count:
        raise CommandError(f'Could not read all questions from a PDF page: expected {choice_count}, found {len(questions)}.')
    for question in questions:
        if not question['prompt']:
            raise CommandError(f"Question {question['number']} has no readable prompt.")
        if mcq and (set(question['options']) != set('abcd') or any(not question['options'].get(key) for key in 'abcd')):
            raise CommandError(f"Question {question['number']} is missing a choice. No database changes were made.")
    return questions


class Command(BaseCommand):
    help = 'Imports the supplied history homework and exam questions as selectable online questions.'

    def add_arguments(self, parser):
        parser.add_argument('--source-dir', default=r'C:\Users\User\Downloads\الموقع')
        parser.add_argument('--dry-run', action='store_true', help='Validate every question without changing the database.')

    def handle(self, *args, **options):
        source = Path(options['source_dir'])
        homework_path = source / 'history-homework.pdf'
        exam_path = source / 'history-exam.pdf'
        if not homework_path.is_file() or not exam_path.is_file():
            raise CommandError('The source folder must contain history-homework.pdf and history-exam.pdf.')

        homework_pdf = pymupdf.open(homework_path)
        exam_pdf = pymupdf.open(exam_path)
        if len(homework_pdf) != 96 or len(exam_pdf) != 24:
            raise CommandError('Unexpected source page counts; expected 96 homework pages and 24 exam pages.')

        lessons = list(Lesson.objects.filter(unit__subject__slug='history').order_by('unit__order', 'order'))
        if len(lessons) != 12:
            raise CommandError(f'Expected 12 history lessons; found {len(lessons)}.')

        bundles = []
        for lesson_index, lesson in enumerate(lessons):
            base = lesson_index * 8
            homework_mcq = []
            homework_written = []
            for offset in range(4):
                homework_mcq.extend(_validate_page(homework_pdf[base + offset], choice_count=10, mcq=True))
            for offset in range(4, 8):
                homework_written.extend(_validate_page(homework_pdf[base + offset], choice_count=5, mcq=False))

            exam_mcq = _validate_page(exam_pdf[lesson_index * 2], choice_count=12, mcq=True)
            exam_written = _validate_page(exam_pdf[lesson_index * 2 + 1], choice_count=2, mcq=False)
            bundles.append((lesson, homework_mcq, homework_written, exam_mcq, exam_written))

        if options['dry_run']:
            self.stdout.write(self.style.SUCCESS(
                f'Validated {sum(len(x[1]) + len(x[2]) for x in bundles)} homework questions and '
                f'{sum(len(x[3]) + len(x[4]) for x in bundles)} exam questions across 12 lessons.'
            ))
            return

        with transaction.atomic():
            for lesson, homework_mcq, homework_written, exam_mcq, exam_written in bundles:
                for kind, title, minutes, source_questions in (
                    ('homework', f'واجب إلكتروني: {lesson.title}', 0, [*homework_mcq, *homework_written]),
                    ('exam', f'امتحان إلكتروني: {lesson.title}', 60, [*exam_mcq, *exam_written]),
                ):
                    assessment, _ = Exam.objects.get_or_create(
                        lesson=lesson, kind=kind, title=title,
                        defaults={
                            'subject': lesson.unit.subject,
                            'duration_minutes': minutes,
                            'instructions': 'اختر الإجابة بالضغط على دائرة الاختيار. اكتب إجابتك في الأسئلة المقالية، ثم سلّم الحل على المنصة.',
                            'is_published': True,
                            'allow_retake': True,
                        },
                    )
                    # Retire the earlier placeholder assessment while preserving its attempt history.
                    Exam.objects.filter(lesson=lesson, kind=kind, is_published=True).exclude(pk=assessment.pk).update(is_published=False)
                    assessment.subject = lesson.unit.subject
                    assessment.duration_minutes = minutes
                    assessment.instructions = 'اختر الإجابة بالضغط على دائرة الاختيار. اكتب إجابتك في الأسئلة المقالية، ثم سلّم الحل على المنصة.'
                    assessment.is_published = True
                    assessment.allow_retake = True
                    assessment.save()

                    existing_questions = list(assessment.questions.order_by('id'))
                    for position, source_question in enumerate(source_questions):
                        prompt = source_question['prompt']
                        question_type = 'mcq' if source_question.get('options') else 'written'
                        defaults = {
                            'question_type': question_type,
                            'option_a': source_question.get('options', {}).get('a', ''),
                            'option_b': source_question.get('options', {}).get('b', ''),
                            'option_c': source_question.get('options', {}).get('c', ''),
                            'option_d': source_question.get('options', {}).get('d', ''),
                            # Answer keys were not included in the supplied PDFs. Keep these for teacher review.
                            'correct': '',
                            'points': 1,
                            'explanation': '',
                        }
                        if position < len(existing_questions):
                            question = existing_questions[position]
                            question.prompt = prompt
                            for field, value in defaults.items():
                                setattr(question, field, value)
                            question.save()
                        else:
                            Question.objects.create(exam=assessment, prompt=prompt, **defaults)

        total_homework = sum(len(x[1]) + len(x[2]) for x in bundles)
        total_exams = sum(len(x[3]) + len(x[4]) for x in bundles)
        self.stdout.write(self.style.SUCCESS(
            f'Imported {total_homework} homework questions and {total_exams} exam questions across 12 lessons. '
            'Questions without an answer key are routed to teacher review.'
        ))
