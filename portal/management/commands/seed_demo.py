from django.core.management.base import BaseCommand
from portal.models import Subject, Unit, Lesson, Resource, Exam, Question, Announcement

class Command(BaseCommand):
    help = 'Adds clearly labeled sample records for local development.'
    def handle(self, *args, **options):
        records=[
            ('اللغة العربية','arabic','⌘','#bd9850','تجربة تجريبية: مهارات اللغة العربية ومراجعة الدروس.'),
            ('اللغة الإنجليزية','english','A','#568da7','تجربة تجريبية: Reading, writing, and language skills.'),
            ('التاريخ المصري','history','◈','#8c6a9b','تجربة تجريبية: موضوعات تاريخية للمراجعة والنقاش.'),
            ('البرمجة والذكاء الاصطناعي','programming','⌘','#5d9079','تجربة تجريبية: أساسيات التفكير الحاسوبي والذكاء الاصطناعي.'),
        ]
        for order,(name,slug,icon,accent,description) in enumerate(records,1):
            subject,_=Subject.objects.get_or_create(slug=slug,defaults={'name':name,'icon':icon,'accent':accent,'description':description,'order':order,'price_egp':15 if slug=='history' else 0})
            unit,_=Unit.objects.get_or_create(subject=subject,title='وحدة تجريبية — محتوى توضيحي',defaults={'order':1})
            lesson,_=Lesson.objects.get_or_create(unit=unit,title='درس تجريبي: طريقة استخدام المنصة',defaults={'summary':'محتوى تجريبي للتوضيح فقط، وليس مادة رسمية أو معتمدة.','order':1})
            exam,_=Exam.objects.get_or_create(subject=subject,title='اختبار تجريبي — تعرّف على المنصة',defaults={'duration_minutes':5,'is_published':True})
            if not exam.questions.exists(): Question.objects.create(exam=exam,prompt='هل هذا المحتوى التجريبي كتاب رسمي معتمد؟',option_a='نعم، محتوى رسمي',option_b='لا، محتوى تجريبي للتوضيح فقط',correct='b',explanation='كل بيانات هذا الأمر تجريبية، ويجب إدخال المحتوى الرسمي من مصادر موثوقة قبل النشر.')
        Announcement.objects.get_or_create(title='تنبيه حول مصادر المنهج',defaults={'body':'ملفات التاريخ مضافة من الملفات التي قدمها مدير المنصة، ولم يتم التحقق من اعتمادها الرسمي.','is_active':True})
        self.stdout.write(self.style.SUCCESS('تمت إضافة بيانات تجريبية واضحة التمييز.'))
