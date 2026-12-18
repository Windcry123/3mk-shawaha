import re
from pathlib import Path

import pymupdf
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import Attempt, AttemptAnswer, Exam, Lesson, Question


ANSWER_MARKER = re.compile(r'(?:·|•)\s*([أبجد])\s*([0-9٠-٩]{2})')
QUESTION_MARKER = re.compile(r'^\s*([0-9٠-٩]{1,2})\s+السؤال\s*$', re.MULTILINE)
GROUP_MARKER = re.compile(r'إجابة\s+جامعة\s*([0-9٠-٩]+)\s*[–-]\s*([0-9٠-٩]+)\s*(?:الأسئلة|األسئلة|الاسئلة|اسئلة)')
ARABIC_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
ANSWER_LETTERS = {'أ': 'a', 'ب': 'b', 'ج': 'c', 'د': 'd'}


def _number(value):
    return int(value.translate(ARABIC_DIGITS))


def _mcq_keys(pages):
    keys = {}
    for page in pages:
        for match in ANSWER_MARKER.finditer(page.get_text()):
            number = _number(match.group(2))
            if number in keys:
                raise CommandError(f'Duplicate answer key entry for question {number}.')
            keys[number] = ANSWER_LETTERS[match.group(1)]
    return keys


def _individual_guides(pages):
    text = '\n'.join(page.get_text() for page in pages)
    matches = list(QUESTION_MARKER.finditer(text))
    guides = {}
    for index, match in enumerate(matches):
        number = _number(match.group(1))
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = re.sub(r'\s+', ' ', text[match.end():end]).strip(' .\n')
        if body:
            guides[number] = body
    return guides


def _grouped_guides(pages):
    text = '\n'.join(page.get_text() for page in pages)
    matches = list(GROUP_MARKER.finditer(text))
    guides = {}
    for index, match in enumerate(matches):
        first, last = _number(match.group(1)), _number(match.group(2))
        start, end = min(first, last), max(first, last)
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = re.sub(r'\s+', ' ', text[match.end():body_end]).strip(' ·\n')
        if not body:
            continue
        label = f'الأسئلة {start}–{end}: {body}'
        for number in range(start, end + 1):
            guides[number] = label
    return guides


class Command(BaseCommand):
    help = 'Imports the supplied history answer keys for automatic MCQ grading and teacher essay review.'

    def add_arguments(self, parser):
        parser.add_argument('--source-dir', default=r'C:\Users\User\Downloads\الموقع')
        parser.add_argument('--dry-run', action='store_true', help='Validate the answer keys without changing the database.')

    def handle(self, *args, **options):
        source = Path(options['source_dir'])
        exam_path = source / 'history-exam-answers.pdf'
        homework_path = source / 'history-homework-answers.pdf'
        if not exam_path.is_file() or not homework_path.is_file():
            raise CommandError('The source folder must contain history-exam-answers.pdf and history-homework-answers.pdf.')

        exam_pdf = pymupdf.open(exam_path)
        homework_pdf = pymupdf.open(homework_path)
        if len(exam_pdf) != 12 or len(homework_pdf) != 26:
            raise CommandError('Unexpected answer key page counts; expected 12 exam pages and 26 homework pages.')

        lessons = list(Lesson.objects.filter(unit__subject__slug='history').order_by('unit__order', 'order'))
        if len(lessons) != 12:
            raise CommandError(f'Expected 12 history lessons; found {len(lessons)}.')

        updates = []
        unmatched_exam_keys = 0
        for index, lesson in enumerate(lessons):
            exam = Exam.objects.filter(lesson=lesson, kind='exam', is_published=True).order_by('-id').first()
            homework = Exam.objects.filter(lesson=lesson, kind='homework', is_published=True).order_by('-id').first()
            if not exam or not homework:
                raise CommandError(f'Missing a published homework or exam for lesson: {lesson.title}.')

            exam_mcq = list(exam.questions.filter(question_type='mcq').order_by('id'))
            exam_written = list(exam.questions.filter(question_type='written').order_by('id'))
            homework_mcq = list(homework.questions.filter(question_type='mcq').order_by('id'))
            homework_written = list(homework.questions.filter(question_type='written').order_by('id'))

            exam_keys = _mcq_keys([exam_pdf[index]])
            if not exam_mcq or not exam_written or not set(range(1, len(exam_mcq) + 1)).issubset(exam_keys):
                raise CommandError(f'Exam answer key does not cover the published questions for lesson: {lesson.title}.')
            unmatched_exam_keys += len(exam_keys) - len(exam_mcq)

            if index == 0:
                homework_mcq_pages = [homework_pdf[0], homework_pdf[1]]
                homework_essay_pages = [homework_pdf[1], homework_pdf[2]]
            elif index == 1:
                homework_mcq_pages = [homework_pdf[3]]
                homework_essay_pages = [homework_pdf[3], homework_pdf[4], homework_pdf[5]]
            else:
                start = 6 + 2 * (index - 2)
                homework_mcq_pages = [homework_pdf[start]]
                homework_essay_pages = [homework_pdf[start], homework_pdf[start + 1]]

            homework_keys = _mcq_keys(homework_mcq_pages)
            if len(homework_mcq) != 40 or set(homework_keys) != set(range(1, 41)):
                raise CommandError(f'Homework answer key does not contain questions 1–40 for lesson: {lesson.title}.')

            if index < 2:
                homework_guides = _individual_guides(homework_essay_pages)
            else:
                homework_guides = _grouped_guides(homework_essay_pages)
            if len(homework_written) != 20 or not set(range(1, 21)).issubset(homework_guides):
                raise CommandError(f'Homework answer guide does not cover written questions 1–20 for lesson: {lesson.title}.')

            exam_guides = _individual_guides([exam_pdf[index]])
            if len(exam_written) != 2 or len(exam_guides) < 2:
                raise CommandError(f'Exam answer guide does not cover both written questions for lesson: {lesson.title}.')

            for number, question in enumerate(exam_mcq, 1):
                key = exam_keys[number]
                if not question.choice_text(key):
                    raise CommandError(f'Exam key points to an empty choice for {lesson.title}, question {number}.')
                updates.append((question, {'correct': key}))
            for question, guide in zip(exam_written, [exam_guides[n] for n in sorted(exam_guides)[-2:]]):
                updates.append((question, {'answer_guide': guide}))

            for number, question in enumerate(homework_mcq, 1):
                key = homework_keys[number]
                if not question.choice_text(key):
                    raise CommandError(f'Homework key points to an empty choice for {lesson.title}, question {number}.')
                updates.append((question, {'correct': key}))
            for number, question in enumerate(homework_written, 1):
                updates.append((question, {'answer_guide': homework_guides[number]}))

        if options['dry_run']:
            self.stdout.write(self.style.SUCCESS(
                f'Validated {len(updates)} answer-key updates across 12 lessons. '
                f'{unmatched_exam_keys} extra exam key entry/entries have no matching published MCQ and will be skipped.'
            ))
            return

        auto_graded_count = 0
        with transaction.atomic():
            for question, fields in updates:
                for field, value in fields.items():
                    setattr(question, field, value)
                question.save(update_fields=list(fields))

            keyed_question_ids = [question.id for question, fields in updates if 'correct' in fields]
            affected_attempt_ids = set()
            for answer in AttemptAnswer.objects.filter(
                question_id__in=keyed_question_ids, points_awarded__isnull=True
            ).select_related('attempt', 'question'):
                answer.is_correct = bool(answer.selected and answer.selected == answer.question.correct)
                answer.points_awarded = answer.question.points if answer.is_correct else 0
                answer.save(update_fields=['is_correct', 'points_awarded'])
                affected_attempt_ids.add(answer.attempt_id)
                auto_graded_count += 1

            for attempt in Attempt.objects.filter(id__in=affected_attempt_ids):
                answers = attempt.answers.all()
                attempt.score = sum(answer.points_awarded or 0 for answer in answers)
                attempt.reviewed = not answers.filter(points_awarded__isnull=True).exists()
                attempt.save(update_fields=['score', 'reviewed'])

        self.stdout.write(self.style.SUCCESS(
            f'Imported answer keys for 480 homework MCQs and 144 exam MCQs. '
            f'Applied automatic grading to {auto_graded_count} previously submitted unanswered MCQs. '
            'Essay answers remain teacher-reviewed using private answer guides. '
            f'Skipped {unmatched_exam_keys} extra exam key entry/entries with no published question.'
        ))
