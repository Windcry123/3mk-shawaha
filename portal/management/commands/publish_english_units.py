import html
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import Attempt, Exam, Lesson, Question, Subject, Unit


GRAMMAR_TASKS = {
    1: [
        'اشرح تكوين Participial Phrase، وبيّن كيف نختار بين -ing و-ed مع مثال صحيح.',
        'وضّح طريقة اختصار جملة موصولة إلى Participial Phrase، واذكر شرط وضوح الفاعل.',
        'ما المقصود بـ Dangling Participle؟ اكتب مثالًا خاطئًا وصححه.',
        'اشرح الفرق بين الصفة المنتهية بـ -ing والصفة المنتهية بـ -ed مع مثالين.',
        'اكتب أمثلة توضح استخدام If Conditionals كما ورد في شرح الوحدة.',
    ],
    2: [
        'اشرح الفرق بين to-infinitive وgerund، واكتب فعلين يتبع كلٌّ منهما.',
        'اكتب جدولًا لفعلين يتبعهما to + infinitive وفعلين يتبعهما verb + ing، مع أمثلة.',
        'اشرح فعلًا يتغير معناه عندما يأتي بعده gerund أو to-infinitive، مع المثالين.',
        'اكتب جملتين صحيحتين: واحدة فيها verb + to-infinitive وأخرى فيها verb + ing.',
        'وضّح معنى go on + gerund وgo on + to-infinitive، مع مثال لكل تركيب.',
    ],
    3: [
        'اشرح تركيب Although / Though / Even though، واذكر نوع الجملة التي تليه.',
        'قارن بين Despite وAlthough من حيث التركيب، واكتب مثالًا صحيحًا لكل منهما.',
        'وضّح استخدام However وNevertheless في الربط بين فكرتين متعارضتين.',
        'اشرح الفرق بين While / Whereas وEven if مع أمثلة مناسبة.',
        'أعد صياغة جملة تنازلية باستخدام Regardless of أو Notwithstanding مع سلامة التركيب.',
    ],
    4: [
        'اشرح معنى Fronting ولماذا يُقدَّم جزء من الجملة إلى بدايتها، مع مثال.',
        'كوّن جملة تركيز باستخدام What-clause، ثم وضّح تركيبها.',
        'اشرح قلب ترتيب الفاعل والفعل بعد تعبير سلبي يبدأ به الكلام، مع مثال.',
        'اكتب مثالًا صحيحًا على Not only أو No sooner مع توضيح القلب المستخدم.',
        'اشرح تركيب So / Such الذي يستدعي القلب، وقدّم مثالًا.',
    ],
    5: [
        'اشرح الفرق في المعنى والاستخدام بين Hard وHardly مع مثال لكل منهما.',
        'قارن بين Late وLately وLater، واستخدم كل كلمة في جملة.',
        'وضّح الفرق بين Most وMostly من حيث الوظيفة والمعنى مع مثالين.',
        'اشرح متى نستخدم Good ومتى نستخدم Well، مع مثال صحيح لكل منهما.',
        'اكتب فقرة قصيرة تستخدم فيها ثلاثة أنواع مختلفة من الظروف الواردة في الوحدة.',
    ],
}


class Command(BaseCommand):
    help = 'Publishes the five English units and unit-level homework and exams.'

    def handle(self, *args, **options):
        subject = Subject.objects.filter(slug='english').first()
        if not subject:
            raise CommandError('لم يتم العثور على مادة اللغة الإنجليزية.')
        if subject.price_egp != 25:
            subject.price_egp = 25
            subject.save(update_fields=['price_egp'])
        base = Path(__file__).resolve().parents[3] / 'static' / 'portal' / 'english'
        bundles = []
        for number in range(1, 6):
            path = base / f'unit{number}-preview.html'
            if not path.is_file():
                raise CommandError(f'ملف الوحدة غير موجود: {path.name}')
            source = path.read_text(encoding='utf-8')
            title_match = re.search(r'<h1[^>]*>(.*?)</h1>', source, re.S)
            if not title_match:
                raise CommandError(f'عنوان الوحدة غير موجود: {path.name}')
            title = html.unescape(re.sub(r'<.*?>', '', title_match.group(1))).strip()
            vocab = self.read_vocab(source, number)
            if len(vocab) < 25:
                raise CommandError(f'الوحدة {number} لا تحتوي 25 مفردة قابلة للاستخدام في الأسئلة.')
            bundles.append((number, title, vocab))

        with transaction.atomic():
            units = []
            for number, title, vocab in bundles:
                unit, _ = Unit.objects.get_or_create(subject=subject, order=number, defaults={'title': title})
                unit.title = title
                unit.save(update_fields=['title'])
                lesson, _ = Lesson.objects.get_or_create(unit=unit, order=1, defaults={'title': title, 'summary': f'شرح ومفردات وقواعد {title}.'})
                lesson.title = title
                lesson.summary = f'شرح ومفردات وقواعد {title}.'
                lesson.save(update_fields=['title', 'summary'])
                units.append((unit, lesson, vocab))

            # Remove the old single demonstration unit after its lesson is safely moved/kept in Unit 1.
            Unit.objects.filter(subject=subject).exclude(order__in=range(1, 6)).delete()
            for number, (unit, lesson, vocab) in enumerate(units, 1):
                meanings = [meaning for _, meaning in vocab]
                for kind, mcq_count, written_count, duration in (
                    ('homework', 25, 5, 0), ('exam', 12, 3, 30),
                ):
                    title = f'{"واجب" if kind == "homework" else "امتحان"} اللغة الإنجليزية — {unit.title}'
                    assessment, _ = Exam.objects.get_or_create(
                        lesson=lesson, kind=kind, title=title,
                        defaults={'subject': subject, 'duration_minutes': duration, 'instructions': 'اختر إجابة واحدة لكل سؤال اختيار، واكتب إجابات المقال في المكان المخصص. راجع شرح الوحدة قبل التسليم.', 'is_published': True, 'allow_retake': True},
                    )
                    assessment.subject = subject
                    assessment.duration_minutes = duration
                    assessment.instructions = 'اختر إجابة واحدة لكل سؤال اختيار، واكتب إجابات المقال في المكان المخصص. راجع شرح الوحدة قبل التسليم.'
                    assessment.is_published = True
                    assessment.allow_retake = True
                    assessment.save()
                    if Attempt.objects.filter(exam=assessment).exists():
                        if assessment.questions.count() != mcq_count + written_count:
                            raise CommandError(f'لا يمكن تعديل تقييم له محاولات سابقة: {assessment.title}')
                        continue
                    assessment.questions.all().delete()
                    for index in range(mcq_count):
                        word, meaning = vocab[index]
                        wrong = []
                        step = 1
                        while len(wrong) < 3:
                            candidate = meanings[(index + step * 7) % len(meanings)]
                            if candidate != meaning and candidate not in wrong:
                                wrong.append(candidate)
                            step += 1
                            if step > len(meanings) * 3:
                                break
                        if len(wrong) != 3:
                            raise CommandError(f'اختيارات غير كافية للسؤال في الوحدة {number}.')
                        options = wrong + [meaning]
                        correct_index = (index * 3 + number) % 4
                        options[correct_index], options[3] = options[3], options[correct_index]
                        Question.objects.create(
                            exam=assessment, question_type='mcq',
                            prompt=f'اختر المعنى العربي الأدق للكلمة: {word}',
                            option_a=options[0], option_b=options[1], option_c=options[2], option_d=options[3],
                            correct='abcd'[correct_index], points=1,
                            explanation=f'{word}: {meaning}',
                        )
                    for index in range(written_count):
                        Question.objects.create(
                            exam=assessment, question_type='written',
                            prompt=GRAMMAR_TASKS[number][index], points=5,
                            answer_guide='تُراجع الإجابة وفق شرح القاعدة وأمثلتها في ملف الوحدة، مع احتساب صحة التركيب والمثال ووضوح التفسير.',
                        )
        self.stdout.write(self.style.SUCCESS('تم تجهيز 5 وحدات إنجليزي، ولكل وحدة واجب 25 اختيارًا + 5 مقالي وامتحان 12 اختيارًا + 3 مقالي.'))

    @staticmethod
    def read_vocab(source, number):
        rows = []
        if number == 1:
            blocks = re.findall(r'<div class="fcw">(.*?)</div></div></div>', source, re.S)
            for block in blocks:
                word = re.search(r'<span class="en">(.*?)</span>', block, re.S)
                meaning = re.search(r'class="vm">(.*?)</div>', block, re.S)
                if word and meaning:
                    rows.append((html.unescape(re.sub(r'<.*?>', '', word.group(1))).strip(), html.unescape(re.sub(r'<.*?>', '', meaning.group(1))).strip()))
        else:
            blocks = re.findall(r'<button[^>]*class="flip".*?</button>', source, re.S)
            for block in blocks:
                word = re.search(r'<span class="word en">(.*?)</span>', block, re.S)
                meaning = re.search(r'<span class="side back">.*?<span class="word en">.*?</span><span>(.*?)</span>', block, re.S)
                if word and meaning:
                    rows.append((html.unescape(re.sub(r'<.*?>', '', word.group(1))).strip(), html.unescape(re.sub(r'<.*?>', '', meaning.group(1))).strip()))
        unique = []
        seen = set()
        for word, meaning in rows:
            if word and meaning and (word.casefold(), meaning) not in seen:
                unique.append((word, meaning))
                seen.add((word.casefold(), meaning))
        return unique
