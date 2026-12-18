from django.core.management.base import BaseCommand
from portal.models import Lesson, Resource, Exam, Question

class Command(BaseCommand):
    help = 'Creates a teacher-review online homework and exam for every imported history lesson.'
    def handle(self, *args, **options):
        lessons=Lesson.objects.filter(unit__subject__slug='history').select_related('unit__subject').order_by('unit__order','order')
        created=0
        for lesson in lessons:
            for kind,title,minutes,points,resource_kind,prompt in [
                ('homework',f'واجب: {lesson.title}',0,20,'homework',f'اكتب إجاباتك على جميع أسئلة واجب «{lesson.title}» في الملف المرفق، مع كتابة رقم كل سؤال.'),
                ('exam',f'امتحان: {lesson.title}',60,100,'exam',f'حل امتحان «{lesson.title}» من الملف المرفق، واكتب إجاباتك مرتبة بأرقام الأسئلة. اكتب الاختيارات بصيغة رقم السؤال ثم الحرف.'),
            ]:
                resource=Resource.objects.filter(lesson=lesson,kind=resource_kind).first()
                instructions='اكتب إجاباتك بترقيم واضح. سيصحح المدرس الحل ويرسل الدرجة والملاحظات.'
                if not resource:
                    instructions += ' راجع ملف الأسئلة المرتبط بالدرس قبل التسليم.'
                assessment,_=Exam.objects.get_or_create(lesson=lesson,kind=kind,title=title,defaults={'subject':lesson.unit.subject,'duration_minutes':minutes,'instructions':instructions,'is_published':True,'allow_retake':True})
                if not assessment.is_published or assessment.duration_minutes!=minutes or not assessment.instructions:
                    assessment.is_published=True; assessment.duration_minutes=minutes; assessment.instructions=instructions; assessment.save(update_fields=['is_published','duration_minutes','instructions'])
                Question.objects.get_or_create(exam=assessment,prompt=prompt,defaults={'question_type':'written','points':points})
                created+=1
        self.stdout.write(self.style.SUCCESS(f'جهزت {created} تقييمًا تفاعليًا لـ {lessons.count()} درسًا. الإجابات الكتابية تظهر للمدير في قائمة التصحيح.'))
