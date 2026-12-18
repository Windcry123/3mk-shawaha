from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from pypdf import PdfReader, PdfWriter
import pymupdf
from portal.models import Subject, Unit, Lesson, Resource, ResourcePreview

UNITS = [
    ('مصر بين الماضي والحاضر', [
        ('بناء الدولة المصرية واستمرارها عبر التاريخ', (1,5), 'الدولة ومقوماتها، الدستور والسلطات، السيادة، ودور الشعب في دعم الدولة.'),
        ('الدولة المصرية القديمة ومقاومة الاحتلال', (6,9), 'موقع مصر ومواردها، الهكسوس، الغزوات القديمة، ومظاهر المقاومة.'),
        ('التحولات الكبرى في مصر في العصر الوسيط', (10,11), 'الفتح الإسلامي، الدول التي تعاقبت على مصر، والعمران والاقتصاد.'),
        ('التحولات الكبرى في مصر في العصر الحديث', (12,13), 'بناء الدولة الحديثة، محمد علي، والتعليم والتدخل الخارجي والديون.'),
    ]),
    ('تحولات القوة وبناء الوعي في العصر الحديث والمعاصر', [
        ('سياسات الاحتلال بمصر في العصر الحديث', (14,15), 'الحملة الفرنسية، الاحتلال البريطاني، بلطة ليمان، والتدخل المالي.'),
        ('صمود الشعب المصري ومقاومة الاحتلال', (16,17), 'الوعي الوطني، ثورة 1919، المرأة، والعمل السياسي ومقاومة الاحتلال.'),
        ('ثورة 23 يوليو والتحولات الكبرى', (18,19), 'مقدمات الثورة، الضباط الأحرار، الإصلاح، وتأميم القناة.'),
        ('الهوية الوطنية في مواجهة الاستعمار الجديد', (20,21), 'الاستعمار الجديد، الوعي والهوية، ودور الأسرة والمدرسة والمؤسسات.'),
    ]),
    ('مصر وقضايا التحرر الوطني', [
        ('حركات التحرر الوطني ضد الاحتلال الفرنسي والإيطالي', (22,23), 'الجزائر وليبيا، عمر المختار، ووسائل المقاومة والتحرر.'),
        ('حركات التحرر الوطني ضد الاحتلال البريطاني والإسباني', (24,25), 'السيطرة البريطانية والإسبانية، المقاومة المسلحة والعمل السياسي.'),
        ('مرتكزات الدور المصري إقليميًا ودوليًا', (26,27), 'موقع مصر، الانتماءات العربية والإفريقية، الأمن القومي والقوة الناعمة.'),
        ('دور مصر في دعم حركات التحرر الوطني', (28,29), 'الدعم السياسي والإعلامي، الجزائر واليمن والعراق وجنوب إفريقيا.'),
    ]),
]

class Command(BaseCommand):
    help = 'Imports the supplied history PDFs and divides them into 3 units and 12 lesson bundles.'

    def add_arguments(self, parser):
        parser.add_argument('--source-dir', default=r'C:\Users\User\Downloads\الموقع', help='Folder containing history-summary.pdf, history-homework.pdf and history-exam.pdf')

    def handle(self, *args, **options):
        source = Path(options['source_dir'])
        required = {name: source / name for name in ('history-summary.pdf','history-homework.pdf','history-exam.pdf')}
        missing = [str(path) for path in required.values() if not path.is_file()]
        if missing:
            raise CommandError('Missing source PDF(s): ' + ', '.join(missing))
        docs = {key: PdfReader(str(path)) for key,path in required.items()}
        if (len(docs['history-homework.pdf'].pages) != 96 or len(docs['history-exam.pdf'].pages) != 24 or len(docs['history-summary.pdf'].pages) != 29):
            raise CommandError('Unexpected page counts. Expected summary=29, homework=96, exam=24; import stopped without changes.')

        subject, _ = Subject.objects.get_or_create(slug='history', defaults={'name':'التاريخ المصري','icon':'◈','accent':'#8c6a9b','order':3,'price_egp':15,'description':'منهج التاريخ مقسم إلى وحدات ودروس، ولكل درس شرح وواجب وامتحان من الملفات المرفوعة.'})
        subject.description='منهج التاريخ مقسم إلى وحدات ودروس، ولكل درس شرح وواجب وامتحان من الملفات المرفوعة.'
        subject.is_official=False
        subject.save(update_fields=['description','is_official'])
        # Remove only the initial placeholder created by the demo-content command.
        Unit.objects.filter(subject=subject,title__startswith='وحدة تجريبية').delete()

        summary_reader=docs['history-summary.pdf']
        homework_reader=docs['history-homework.pdf']
        exam_reader=docs['history-exam.pdf']
        n=0
        for unit_index,(unit_title,lessons) in enumerate(UNITS,1):
            unit,_=Unit.objects.get_or_create(subject=subject,title=unit_title,defaults={'order':unit_index})
            if unit.order != unit_index:
                unit.order=unit_index; unit.save(update_fields=['order'])
            for lesson_index,(lesson_title,summary_pages,description) in enumerate(lessons,1):
                n += 1
                lesson,_=Lesson.objects.get_or_create(unit=unit,title=lesson_title,defaults={'order':lesson_index})
                lesson.order=lesson_index
                lesson.summary=description
                lesson.save(update_fields=['order','summary'])
                homework_pages=((n-1)*8+1,n*8)
                exam_pages=((n-1)*2+1,n*2)
                parts=[
                    ('explanation','شرح وملخص الدرس',summary_reader,*summary_pages),
                    ('homework','واجب الدرس',homework_reader,*homework_pages),
                    ('exam','امتحان الدرس',exam_reader,*exam_pages),
                ]
                for kind,label,reader,first,last in parts:
                    filename=f'history/u{unit_index}/lesson-{lesson_index:02d}-{kind}.pdf'
                    writer=PdfWriter()
                    for page_index in range(first-1,last): writer.add_page(reader.pages[page_index])
                    import io
                    stream=io.BytesIO(); writer.write(stream)
                    # Replace only this import's known generated asset so reruns are safe.
                    if default_storage.exists(filename): default_storage.delete(filename)
                    default_storage.save(filename,ContentFile(stream.getvalue()))
                    title=f'{lesson_title} — {label}'
                    resource,_=Resource.objects.update_or_create(subject=subject,lesson=lesson,title=title,defaults={'kind':kind,'file':filename,'body':f'مقتطف من الملف الذي رفعه مدير المنصة. الصفحات الأصلية: {first}–{last}. لم يُصنّف كمصدر رسمي.','is_official':False})
                    preview_doc=pymupdf.open(stream=stream.getvalue(),filetype='pdf')
                    for page_number,page in enumerate(preview_doc,1):
                        preview_name=f'history/previews/u{unit_index}/lesson-{lesson_index:02d}-{kind}-{page_number:02d}.jpg'
                        if not default_storage.exists(preview_name):
                            pix=page.get_pixmap(matrix=pymupdf.Matrix(1.25,1.25),alpha=False)
                            default_storage.save(preview_name,ContentFile(pix.tobytes('jpg',jpg_quality=82)))
                        ResourcePreview.objects.update_or_create(resource=resource,page_number=page_number,defaults={'image':preview_name})
                    preview_doc.close()
        self.stdout.write(self.style.SUCCESS(f'Imported 3 units, {n} lessons and {n*3} lesson PDFs under {settings.MEDIA_ROOT}.'))
