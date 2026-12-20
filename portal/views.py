from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
import math
from .forms import SignUpForm, ProfileForm, PostForm, CommentForm, AdminGrantForm, WalletTopUpForm, SupportTicketForm, SupportMessageForm, TeamMembershipForm
from .models import Subject, Post, Comment, Like, Report, Exam, Attempt, AttemptAnswer, LessonProgress, Lesson, Announcement, Profile, Resource, ResourcePreview, WalletTopUp, SubjectPurchase, SupportTicket, SupportMessage, TeamMembership


def _ordered_subject_lessons(subject):
    return list(Lesson.objects.filter(unit__subject=subject).select_related('unit').order_by('unit__order','order','id'))

def _can_manage_support(user):
    if not user.is_authenticated:
        return False
    return user.is_staff or TeamMembership.objects.filter(user=user,department=TeamMembership.Department.TECH_SUPPORT).exists()


def _lesson_gate_message(request, lesson):
    """Return a student-facing reason when a lesson or assessment is locked."""
    if request.user.is_authenticated and request.user.is_staff:
        return ''
    lessons=_ordered_subject_lessons(lesson.unit.subject)
    try:
        index=next(i for i,item in enumerate(lessons) if item.id==lesson.id)
    except StopIteration:
        return ''
    if index==0:
        return ''
    previous=lessons[index-1]
    previous_exam=previous.exams.filter(kind='exam',is_published=True).order_by('id').first()
    if not previous_exam:
        return ''
    if request.user.is_authenticated and Attempt.objects.filter(exam=previous_exam,student=request.user,is_complete=True).exists():
        return ''
    return f'لازم تحل امتحان درس «{previous.title}» الأول عشان تفتح الدرس ده.'


def _homework_gate_message(request, exam):
    if exam.kind!='exam' or not exam.lesson_id or (request.user.is_authenticated and request.user.is_staff):
        return ''
    homework=exam.lesson.exams.filter(kind='homework',is_published=True).order_by('id').first()
    if not homework:
        return ''
    if request.user.is_authenticated and Attempt.objects.filter(exam=homework,student=request.user,is_complete=True).exists():
        return ''
    return f'حل واجب درس «{exam.lesson.title}» وسلّمه الأول عشان يفتح الامتحان.'

IN_DEVELOPMENT_SUBJECT_SLUGS = frozenset({'arabic', 'english', 'programming'})

def _subject_locked_for_user(subject, user):
    if not subject or user.is_staff:
        return False
    if subject.slug in IN_DEVELOPMENT_SUBJECT_SLUGS:
        return True
    if subject.price_egp > 0:
        return not (user.is_authenticated and SubjectPurchase.objects.filter(user=user, subject=subject).exists())
    return False

def _locked_subject_message(subject):
    if subject.price_egp > 0:
        return 'افتح مادة التاريخ من المحفظة بعد شحن ١٥ جنيه.'
    return 'المادة جاري العمل عليها، وهتكون متاحة قريبًا.'

def _locked_subject_destination(subject):
    return redirect('wallet') if subject.price_egp > 0 else redirect('home')

def home(request):
    subjects=Subject.objects.annotate(lesson_count=Count('units__lessons')).order_by('order')
    paid_subject_slugs=set(Subject.objects.filter(price_egp__gt=0).values_list('slug',flat=True))
    unavailable=set() if request.user.is_staff else set(IN_DEVELOPMENT_SUBJECT_SLUGS)
    if not request.user.is_staff:
        if request.user.is_authenticated:
            unavailable.update(Subject.objects.filter(price_egp__gt=0).exclude(purchases__user=request.user).values_list('slug',flat=True))
        else:
            unavailable.update(paid_subject_slugs)
    return render(request, 'portal/home.html', {'subjects':subjects, 'locked_subject_slugs':unavailable, 'paid_subject_slugs':paid_subject_slugs, 'posts':Post.objects.select_related('author').annotate(likes_count=Count('likes')).order_by('-created_at')[:3], 'announcements':Announcement.objects.filter(is_active=True)[:3]})

def signup(request):
    form=SignUpForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        user=form.save(); Profile.objects.get_or_create(user=user); login(request,user); messages.success(request,'أهلاً بيك في مجتمع Fokkaha Bac'); return redirect('home')
    return render(request,'portal/form_page.html',{'form':form,'title':'إنشاء حساب جديد','submit':'ابدأ رحلتك'})

def subject_detail(request, slug):
    subject=get_object_or_404(Subject,slug=slug)
    has_access=not _subject_locked_for_user(subject, request.user)
    preview_only=bool(not has_access and subject.price_egp>0 and subject.slug not in IN_DEVELOPMENT_SUBJECT_SLUGS)
    if not has_access and not preview_only:
        messages.info(request, _locked_subject_message(subject))
        return _locked_subject_destination(subject)
    completed_ids=set(LessonProgress.objects.filter(student=request.user,lesson__unit__subject=subject).values_list('lesson_id',flat=True)) if request.user.is_authenticated else set()
    locked_ids={lesson.id for lesson in _ordered_subject_lessons(subject)} if preview_only else set()
    lessons=_ordered_subject_lessons(subject)
    if not preview_only:
        for lesson in lessons[1:]:
            if _lesson_gate_message(request,lesson): locked_ids.add(lesson.id)
    return render(request,'portal/subject.html',{'subject':subject,'units':subject.units.prefetch_related('lessons__resources'),'resources':subject.resources.order_by('-created_at'),'exams':subject.exams.filter(is_published=True),'completed_ids':completed_ids,'locked_ids':locked_ids,'preview_only':preview_only})

@login_required
def wallet(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    history = Subject.objects.filter(slug='history').first()
    history_purchase = SubjectPurchase.objects.filter(user=request.user, subject=history).first() if history else None
    return render(request, 'portal/wallet.html', {
        'profile': profile,
        'topups': WalletTopUp.objects.filter(user=request.user)[:10],
        'form': WalletTopUpForm(),
        'recipient_number': settings.PAYMENT_RECIPIENT_NUMBER,
        'history': history,
        'history_purchase': history_purchase,
    })

@login_required
@require_POST
def start_wallet_topup(request):
    form = WalletTopUpForm(request.POST)
    if not form.is_valid():
        profile, _ = Profile.objects.get_or_create(user=request.user)
        history = Subject.objects.filter(slug='history').first()
        return render(request, 'portal/wallet.html', {
            'profile': profile, 'topups': WalletTopUp.objects.filter(user=request.user)[:10],
            'form': form, 'recipient_number': settings.PAYMENT_RECIPIENT_NUMBER, 'history': history,
            'history_purchase': SubjectPurchase.objects.filter(user=request.user, subject=history).first() if history else None,
        })
    WalletTopUp.objects.create(
        user=request.user,
        amount=form.cleaned_data['amount'],
        channel=form.cleaned_data['channel'],
        transfer_reference=form.cleaned_data['transfer_reference'],
        sender_mobile=form.cleaned_data['mobile'],
    )
    messages.success(request, 'وصل طلب الشحن. الرصيد هيتضاف بعد مراجعة التحويل واعتماده من الإدارة.')
    return redirect('wallet')

@login_required
@require_POST
def purchase_subject(request, slug):
    subject = get_object_or_404(Subject, slug=slug, price_egp__gt=0)
    if SubjectPurchase.objects.filter(user=request.user, subject=subject).exists():
        return redirect('subject', slug=subject.slug)
    profile, _ = Profile.objects.get_or_create(user=request.user)
    with transaction.atomic():
        profile = Profile.objects.select_for_update().get(pk=profile.pk)
        existing = SubjectPurchase.objects.filter(user=request.user, subject=subject).first()
        if existing:
            return redirect('subject', slug=subject.slug)
        if profile.wallet_balance < subject.price_egp:
            messages.warning(request, 'رصيدك مش كفاية لفتح التاريخ. اشحن محفظتك الأول.')
            return redirect('wallet')
        profile.wallet_balance -= subject.price_egp
        profile.save(update_fields=['wallet_balance'])
        SubjectPurchase.objects.create(user=request.user, subject=subject, amount_paid=subject.price_egp)
    messages.success(request, f'تم فتح مادة {subject.name} بنجاح.')
    return redirect('subject', slug=subject.slug)

def lesson_detail(request, lesson_id):
    lesson=get_object_or_404(Lesson.objects.select_related('unit__subject').prefetch_related('resources'),pk=lesson_id)
    if _subject_locked_for_user(lesson.unit.subject, request.user):
        messages.info(request, _locked_subject_message(lesson.unit.subject))
        return _locked_subject_destination(lesson.unit.subject)
    gate_message=_lesson_gate_message(request,lesson)
    if gate_message:
        messages.warning(request,gate_message)
        return redirect_to_login(request.get_full_path()) if not request.user.is_authenticated else redirect('subject',slug=lesson.unit.subject.slug)
    done=request.user.is_authenticated and LessonProgress.objects.filter(student=request.user,lesson=lesson).exists()
    resources={r.kind:r for r in lesson.resources.all()}
    assessments=lesson.exams.filter(is_published=True).prefetch_related('questions').order_by('-kind','id')
    homework_submitted=request.user.is_authenticated and Attempt.objects.filter(exam__lesson=lesson,exam__kind='homework',exam__is_published=True,student=request.user,is_complete=True).exists()
    locked_assessment_ids=set()
    if not homework_submitted and not (request.user.is_authenticated and request.user.is_staff):
        locked_assessment_ids=set(assessments.filter(kind='exam').values_list('id',flat=True))
    return render(request,'portal/lesson.html',{'lesson':lesson,'subject':lesson.unit.subject,'resources':resources,'done':done,'assessments':assessments,'homework_submitted':homework_submitted,'locked_assessment_ids':locked_assessment_ids})


def _resource_access_redirect(request, resource):
    subject = resource.subject
    if _subject_locked_for_user(subject, request.user):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        messages.info(request, _locked_subject_message(subject))
        return _locked_subject_destination(subject)
    if resource.lesson:
        gate_message = _lesson_gate_message(request, resource.lesson)
        if gate_message:
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            messages.warning(request, gate_message)
            return redirect('subject', slug=subject.slug)
        if resource.kind == 'exam' and not (request.user.is_authenticated and request.user.is_staff):
            homework = resource.lesson.exams.filter(kind='homework', is_published=True).order_by('id').first()
            submitted = request.user.is_authenticated and homework and Attempt.objects.filter(
                exam=homework, student=request.user, is_complete=True
            ).exists()
            if homework and not submitted:
                messages.warning(request, f'حل واجب درس «{resource.lesson.title}» وسلّمه الأول عشان يفتح الامتحان.')
                return redirect('lesson', lesson_id=resource.lesson_id)
    return None


def resource_file(request, resource_id):
    resource = get_object_or_404(Resource.objects.select_related('subject', 'lesson__unit__subject'), pk=resource_id)
    denied = _resource_access_redirect(request, resource)
    if denied:
        return denied
    if not resource.file:
        raise Http404('الملف غير متاح')
    return FileResponse(resource.file.open('rb'), content_type='application/pdf')


def resource_preview(request, resource_id, page_number):
    resource = get_object_or_404(Resource.objects.select_related('subject', 'lesson__unit__subject'), pk=resource_id)
    denied = _resource_access_redirect(request, resource)
    if denied:
        return denied
    preview = get_object_or_404(ResourcePreview, resource=resource, page_number=page_number)
    if not preview.image:
        raise Http404('معاينة الصفحة غير متاحة')
    return FileResponse(preview.image.open('rb'), content_type='image/jpeg')


def community_attachment(request, post_id, kind):
    post = get_object_or_404(Post, pk=post_id)
    if kind == 'image':
        field, content_type = post.image, 'image/jpeg'
    elif kind == 'pdf':
        field, content_type = post.pdf, 'application/pdf'
    else:
        raise Http404('المرفق غير متاح')
    if not field:
        raise Http404('المرفق غير متاح')
    return FileResponse(field.open('rb'), content_type=content_type)

def community(request):
    posts=Post.objects.select_related('author').annotate(likes_count=Count('likes')).order_by('-created_at')
    return render(request,'portal/community.html',{'posts':posts,'form':PostForm()})

@login_required
@require_POST
def create_post(request):
    form=PostForm(request.POST,request.FILES)
    if form.is_valid():
        post=form.save(commit=False); post.author=request.user; post.save(); messages.success(request,'تم نشر مشاركتك.')
    else:
        errors=' '.join(str(error) for error in form.errors.values())
        messages.error(request,errors or 'تعذر نشر المشاركة. راجع النص والمرفقات.')
    return redirect('community')

@login_required
@require_POST
def comment_post(request, post_id):
    post=get_object_or_404(Post,pk=post_id); form=CommentForm(request.POST)
    if form.is_valid():
        comment=form.save(commit=False); comment.post=post; comment.author=request.user
        parent=request.POST.get('parent'); comment.parent=Comment.objects.filter(pk=parent,post=post).first() if parent else None; comment.save()
    return redirect('community')

@login_required
@require_POST
def like_post(request, post_id):
    post=get_object_or_404(Post,pk=post_id); like=Like.objects.filter(post=post,user=request.user)
    like.delete() if like.exists() else Like.objects.create(post=post,user=request.user)
    return redirect(request.POST.get('next') or 'community')

@login_required
@require_POST
def delete_post(request, post_id):
    post=get_object_or_404(Post,pk=post_id)
    if post.author_id!=request.user.id and not request.user.is_staff: return HttpResponseForbidden('غير مسموح')
    post.delete(); messages.success(request,'تم حذف المنشور.'); return redirect('community')

@login_required
@require_POST
def report_post(request, post_id):
    post=get_object_or_404(Post,pk=post_id); Report.objects.get_or_create(post=post,reporter=request.user,defaults={'reason':request.POST.get('reason','')[:300]})
    messages.info(request,'وصل بلاغك لفريق الإشراف.'); return redirect('community')

@login_required
def exams(request):
    exams=list(Exam.objects.filter(is_published=True).select_related('subject','lesson__unit__subject'))
    if not request.user.is_staff:
        exams=[exam for exam in exams if not _subject_locked_for_user(exam.lesson.unit.subject if exam.lesson_id else exam.subject, request.user)]
    locked_exam_messages={}
    for exam in exams:
        if exam.lesson_id:
            lesson_gate=_lesson_gate_message(request,exam.lesson)
            if lesson_gate:
                exam.lock_message='أكمل امتحان الدرس السابق أولًا'
                locked_exam_messages[exam.id]=exam.lock_message
                continue
        homework_gate=_homework_gate_message(request,exam)
        if homework_gate:
            exam.lock_message='حل واجب الدرس أولًا'
            locked_exam_messages[exam.id]=exam.lock_message
    return render(request,'portal/exams.html',{'exams':exams,'locked_exam_ids':set(locked_exam_messages),'attempts':Attempt.objects.filter(student=request.user).select_related('exam','exam__subject','exam__lesson')[:12]})

@login_required
def take_exam(request, exam_id):
    exam=get_object_or_404(Exam.objects.select_related('subject','lesson__unit__subject').prefetch_related('questions'),pk=exam_id,is_published=True); questions=list(exam.questions.all())
    exam_subject=exam.lesson.unit.subject if exam.lesson_id else exam.subject
    if _subject_locked_for_user(exam_subject, request.user):
        messages.info(request, _locked_subject_message(exam_subject))
        return _locked_subject_destination(exam_subject)
    session_key=f'exam_started_{exam.id}'
    homework_key=f'homework_flow_{exam.id}'
    if exam.lesson_id:
        lesson_gate=_lesson_gate_message(request,exam.lesson)
        if lesson_gate:
            messages.warning(request,lesson_gate)
            return redirect('subject',slug=exam.lesson.unit.subject.slug)
    homework_gate=_homework_gate_message(request,exam)
    if homework_gate:
        messages.warning(request,homework_gate)
        return redirect('lesson',lesson_id=exam.lesson_id) if exam.lesson_id else redirect('exams')
    previous=Attempt.objects.filter(exam=exam,student=request.user).order_by('-completed_at').first()
    if previous and not exam.allow_retake:
        return redirect('exam_result',attempt_id=previous.id)
    if not questions:
        messages.info(request,'التقييم لم يجهزه المدرس بعد.')
        return redirect('lesson',lesson_id=exam.lesson_id) if exam.lesson_id else redirect('exams')
    if exam.kind=='homework':
        flow=request.session.get(homework_key) or {'index':0,'selections':{},'responses':{},'checked':False,'selected':''}
        current_index=min(max(int(flow.get('index',0)),0),len(questions)-1)
        current_question=questions[current_index]
        error=''
        notice=''
        if request.method=='POST':
            action=request.POST.get('action','')
            posted_question=request.POST.get('question_id','')
            # The server owns the current step so changing a hidden index cannot skip questions.
            if posted_question!=str(current_question.id):
                messages.error(request,'جاوب على السؤال الحالي قبل ما تنتقل للسؤال اللي بعده.')
            elif action=='check' and current_question.question_type=='mcq':
                selected=request.POST.get(f'q{current_question.id}','')
                allowed={'a':current_question.option_a,'b':current_question.option_b,'c':current_question.option_c,'d':current_question.option_d}
                flow['selected']=selected if allowed.get(selected) else ''
                if not flow['selected']:
                    error='اختار إجابة الأول.'
                elif not current_question.correct:
                    error='الإجابة النموذجية لهذا السؤال غير متاحة حاليًا. بلغ المدرس عشان يراجعها.'
                elif flow['selected']!=current_question.correct:
                    error='خطأ، جرّب إجابة تانية.'
                else:
                    flow['checked']=True
                    notice='إجابة صحيحة! تقدر تنتقل للسؤال اللي بعده.'
                request.session[homework_key]=flow
            elif action=='next':
                if current_question.question_type=='mcq':
                    if not flow.get('checked'):
                        error='اختار الإجابة الصحيحة عشان تقدر تكمل.'
                    else:
                        flow['selections'][str(current_question.id)]=current_question.correct
                        flow['index']=current_index+1
                        if flow['index']<len(questions):
                            flow['checked']=False
                            flow['selected']=''
                else:
                    response=request.POST.get(f'q{current_question.id}','').strip()[:10000]
                    if not response:
                        error='اكتب إجابتك قبل ما تنتقل للسؤال اللي بعده.'
                    else:
                        flow['responses'][str(current_question.id)]=response
                        flow['index']=current_index+1
                if not error:
                    if flow['index']>=len(questions):
                        flow['index']=len(questions)-1
                        flow['ready_to_submit']=True
                        current_index=len(questions)-1
                        current_question=questions[current_index]
                    request.session[homework_key]=flow
            elif action=='submit' and flow.get('ready_to_submit'):
                attempt=Attempt.objects.create(exam=exam,student=request.user,total=sum(q.points for q in questions),reviewed=True,is_complete=True)
                score=0
                for q in questions:
                    if q.question_type=='written':
                        response=flow.get('responses',{}).get(str(q.id),'')
                        AttemptAnswer.objects.create(attempt=attempt,question=q,response=response,points_awarded=None)
                        attempt.reviewed=False
                    else:
                        selected=flow.get('selections',{}).get(str(q.id),'')
                        if q.correct:
                            correct=bool(selected and selected==q.correct)
                            awarded=q.points if correct else 0
                            score+=awarded
                            AttemptAnswer.objects.create(attempt=attempt,question=q,selected=selected,is_correct=correct,points_awarded=awarded)
                        else:
                            AttemptAnswer.objects.create(attempt=attempt,question=q,selected=selected,is_correct=None,points_awarded=None)
                            attempt.reviewed=False
                attempt.score=score
                attempt.save(update_fields=['score','reviewed'])
                request.session.pop(homework_key,None)
                return redirect('exam_result',attempt_id=attempt.id)
            else:
                error='كمل خطوات الواجب بالترتيب عشان تسلّم إجاباتك.'

        if flow.get('index',0)>=len(questions):
            flow['index']=len(questions)-1
        current_index=flow['index']
        current_question=questions[current_index]
        if request.method=='GET' and flow.get('checked'):
            notice='إجابة صحيحة! تقدر تنتقل للسؤال اللي بعده.'
        resources={r.kind:r for r in exam.lesson.resources.all()} if exam.lesson_id else {}
        return render(request,'portal/take_exam.html',{
            'exam':exam,'questions':questions,'question':current_question,
            'question_number':current_index+1,'question_count':len(questions),
            'selected':flow.get('selected',''),'checked':flow.get('checked',False),
            'saved_response':flow.get('responses',{}).get(str(current_question.id),''),
            'ready_to_submit':flow.get('ready_to_submit',False),
            'error':error,'notice':notice,'resources':resources,
        })
    exam_flow_key=f'exam_flow_{exam.id}'
    flow=request.session.get(exam_flow_key) or {'index':0,'selections':{},'responses':{},'selected':''}
    current_index=min(max(int(flow.get('index',0)),0),len(questions)-1)
    current_question=questions[current_index]
    if exam.duration_minutes and not request.session.get(session_key):
        request.session[session_key]=timezone.now().timestamp()
    started=request.session.get(session_key,timezone.now().timestamp())
    timed_out=bool(exam.duration_minutes and timezone.now().timestamp()-started>exam.duration_minutes*60+5)
    error=''

    def finish_exam():
        attempt=Attempt.objects.create(exam=exam,student=request.user,total=sum(q.points for q in questions),reviewed=True)
        score=0
        for q in questions:
            if q.question_type=='written':
                response=flow.get('responses',{}).get(str(q.id),'')
                AttemptAnswer.objects.create(attempt=attempt,question=q,response=response,points_awarded=None)
                attempt.reviewed=False
            else:
                selected=flow.get('selections',{}).get(str(q.id),'')
                allowed={'a':q.option_a,'b':q.option_b,'c':q.option_c,'d':q.option_d}
                if not allowed.get(selected): selected=''
                if q.correct:
                    correct=bool(selected and selected==q.correct)
                    awarded=q.points if correct else 0
                    score+=awarded
                    AttemptAnswer.objects.create(attempt=attempt,question=q,selected=selected,is_correct=correct,points_awarded=awarded)
                else:
                    AttemptAnswer.objects.create(attempt=attempt,question=q,selected=selected,is_correct=None,points_awarded=None)
                    attempt.reviewed=False
        attempt.score=score
        attempt.is_complete=all(
            bool(flow.get('responses',{}).get(str(q.id))) if q.question_type=='written'
            else bool(flow.get('selections',{}).get(str(q.id)))
            for q in questions
        )
        attempt.save(update_fields=['score','reviewed','is_complete'])
        request.session.pop(exam_flow_key,None)
        request.session.pop(session_key,None)
        return attempt

    if request.method=='POST':
        posted_question=request.POST.get('question_id','')
        action=request.POST.get('action','')
        if posted_question==str(current_question.id):
            if current_question.question_type=='written':
                current_response=request.POST.get(f'q{current_question.id}','').strip()[:10000]
                if current_response: flow['responses'][str(current_question.id)]=current_response
            else:
                selected=request.POST.get(f'q{current_question.id}','')
                allowed={'a':current_question.option_a,'b':current_question.option_b,'c':current_question.option_c,'d':current_question.option_d}
                if allowed.get(selected): flow['selections'][str(current_question.id)]=selected
        if timed_out or action=='timeout':
            attempt=finish_exam()
            return redirect('exam_result',attempt_id=attempt.id)
        if posted_question!=str(current_question.id):
            error='جاوب على السؤال الحالي قبل ما تنتقل للسؤال اللي بعده.'
        elif action in ('next','submit'):
            has_answer=(bool(flow.get('responses',{}).get(str(current_question.id))) if current_question.question_type=='written'
                        else bool(flow.get('selections',{}).get(str(current_question.id))))
            if not has_answer:
                error='جاوب على السؤال قبل ما تكمل.'
            elif action=='submit' and current_index==len(questions)-1:
                request.session[exam_flow_key]=flow
                attempt=finish_exam()
                return redirect('exam_result',attempt_id=attempt.id)
            elif action=='next' and current_index<len(questions)-1:
                flow['index']=current_index+1
                flow['selected']=''
                request.session[exam_flow_key]=flow
                current_index+=1
                current_question=questions[current_index]
            else:
                error='تنقّل بين الأسئلة بالترتيب، وبعد آخر سؤال سلّم الامتحان.'
        request.session[exam_flow_key]=flow

    started=request.session.get(session_key,timezone.now().timestamp())
    remaining=max(0,math.ceil(exam.duration_minutes*60-(timezone.now().timestamp()-started))) if exam.duration_minutes else None
    resources={r.kind:r for r in exam.lesson.resources.all()} if exam.lesson_id else {}
    return render(request,'portal/take_exam.html',{
        'exam':exam,'questions':questions,'question':current_question,
        'question_number':current_index+1,'question_count':len(questions),
        'selected':flow.get('selections',{}).get(str(current_question.id),''),
        'saved_response':flow.get('responses',{}).get(str(current_question.id),''),
        'remaining_seconds':remaining,'resources':resources,'error':error,
    })

@login_required
def exam_result(request, attempt_id):
    attempt=get_object_or_404(Attempt.objects.select_related('exam','exam__subject').prefetch_related('answers__question'),pk=attempt_id,student=request.user)
    return render(request,'portal/result.html',{'attempt':attempt})

@login_required
@user_passes_test(lambda u:u.is_staff)
def grade_attempt(request, attempt_id):
    attempt=get_object_or_404(Attempt.objects.select_related('exam','student').prefetch_related('answers__question'),pk=attempt_id)
    if request.method=='POST':
        feedback=request.POST.get('teacher_feedback','')[:3000]
        total_score=0; total_points=0; pending=False
        for answer in attempt.answers.all():
            points=answer.question.points; total_points+=points
            if answer.question.question_type=='written' or answer.points_awarded is None:
                raw=request.POST.get(f'grade_{answer.id}','').strip()
                if raw=='': pending=True; continue
                try: awarded=int(raw)
                except ValueError: awarded=-1
                if awarded<0 or awarded>points:
                    messages.error(request,f'درجة السؤال يجب أن تكون بين 0 و{points}.')
                    return render(request,'portal/grade_attempt.html',{'attempt':attempt})
                answer.points_awarded=awarded
                answer.is_correct=awarded==points
                answer.teacher_feedback=request.POST.get(f'feedback_{answer.id}','')[:1500]
                answer.save(update_fields=['points_awarded','is_correct','teacher_feedback'])
            total_score+=answer.points_awarded or 0
        attempt.score=total_score; attempt.total=total_points; attempt.reviewed=not pending; attempt.teacher_feedback=feedback
        attempt.save(update_fields=['score','total','reviewed','teacher_feedback'])
        messages.success(request,'تم حفظ التصحيح.' if attempt.reviewed else 'تم حفظ الدرجات، وباقي إجابات كتابية لم تُصحح بعد.')
        return redirect('grade_attempt',attempt_id=attempt.id)
    return render(request,'portal/grade_attempt.html',{'attempt':attempt})

@user_passes_test(lambda u:u.is_staff)
def pending_reviews(request):
    attempts=Attempt.objects.filter(reviewed=False).select_related('student','exam','exam__subject').order_by('completed_at')
    return render(request,'portal/pending_reviews.html',{'attempts':attempts})

@login_required
def progress(request):
    subjects=Subject.objects.prefetch_related('units__lessons'); stats=[]
    for s in subjects:
        lessons=Lesson.objects.filter(unit__subject=s); total=lessons.count(); done=LessonProgress.objects.filter(student=request.user,lesson__unit__subject=s).count()
        stats.append({'subject':s,'total':total,'done':done,'percent':round(done*100/total) if total else 0,'next':lessons.exclude(progress__student=request.user).first()})
    return render(request,'portal/progress.html',{'stats':stats,'attempts':Attempt.objects.filter(student=request.user).select_related('exam','exam__subject').order_by('-completed_at')[:8]})

@login_required
@require_POST
def complete_lesson(request, lesson_id):
    lesson=get_object_or_404(Lesson.objects.select_related('unit__subject'),pk=lesson_id)
    if _subject_locked_for_user(lesson.unit.subject, request.user):
        messages.info(request, _locked_subject_message(lesson.unit.subject))
        return _locked_subject_destination(lesson.unit.subject)
    gate_message=_lesson_gate_message(request,lesson)
    if gate_message:
        messages.warning(request,gate_message)
        return redirect('subject',slug=lesson.unit.subject.slug)
    LessonProgress.objects.get_or_create(student=request.user,lesson=lesson)
    return redirect('progress')

@login_required
def profile(request):
    profile,_=Profile.objects.get_or_create(user=request.user)
    form=ProfileForm(request.POST or None,request.FILES or None,instance=request.user,initial={'phone_number':profile.phone_number or ''})
    if request.method=='POST' and form.is_valid(): form.save(); messages.success(request,'اتحدث ملفك الشخصي.'); return redirect('profile')
    return render(request,'portal/profile.html',{'form':form,'posts':request.user.posts.order_by('-created_at')[:5],'attempts':request.user.attempts.count()})

@login_required
def support_center(request):
    is_support_agent=_can_manage_support(request.user)
    form = SupportTicketForm()
    if request.method == 'POST' and not is_support_agent:
        form = SupportTicketForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                ticket = form.save(commit=False)
                ticket.student = request.user
                ticket.save()
                SupportMessage.objects.create(ticket=ticket, author=request.user, body=form.cleaned_data['message'])
            messages.success(request, 'وصل طلبك لفريق الدعم الفني. تقدر تتابع الرد من هنا.')
            return redirect('support_ticket', ticket_id=ticket.id)

    if is_support_agent:
        tickets = SupportTicket.objects.select_related('student','assigned_to').prefetch_related('messages').order_by('status', '-updated_at')
        context = {'tickets':tickets, 'open_count':tickets.exclude(status=SupportTicket.Status.RESOLVED).count()}
    else:
        tickets = SupportTicket.objects.filter(student=request.user).prefetch_related('messages').order_by('-updated_at')
        context = {'tickets':tickets, 'form':form}
    context['is_support_agent']=is_support_agent
    return render(request, 'portal/support.html', context)

@login_required
def support_ticket(request, ticket_id):
    ticket = get_object_or_404(
        SupportTicket.objects.select_related('student','assigned_to').prefetch_related('messages__author'),
        pk=ticket_id,
    )
    is_support_agent=_can_manage_support(request.user)
    if ticket.student_id != request.user.id and not is_support_agent:
        raise Http404

    form = SupportMessageForm(request.POST or None)
    if request.method == 'POST' and 'send_message' in request.POST and form.is_valid():
        with transaction.atomic():
            message = form.save(commit=False)
            message.ticket = ticket
            message.author = request.user
            message.save()
            ticket.status = SupportTicket.Status.WAITING_STUDENT if is_support_agent else SupportTicket.Status.IN_PROGRESS
            if is_support_agent and not ticket.assigned_to_id:
                ticket.assigned_to = request.user
            ticket.save(update_fields=['status','assigned_to','updated_at'])
        messages.success(request, 'تم إرسال ردك.')
        return redirect('support_ticket', ticket_id=ticket.id)

    if request.method == 'POST' and 'update_status' in request.POST and is_support_agent:
        status = request.POST.get('status')
        valid_statuses = {choice for choice, _label in SupportTicket.Status.choices}
        if status in valid_statuses:
            ticket.status = status
            if not ticket.assigned_to_id:
                ticket.assigned_to = request.user
            ticket.save(update_fields=['status','assigned_to','updated_at'])
            messages.success(request, 'تم تحديث حالة الطلب.')
            return redirect('support_ticket', ticket_id=ticket.id)
        messages.error(request, 'حالة الطلب غير صحيحة.')

    latest_message = ticket.messages.order_by('-created_at','-id').first()
    messages_list=list(ticket.messages.select_related('author'))
    support_message_ids={item.id for item in messages_list if _can_manage_support(item.author)}
    return render(request, 'portal/support_ticket.html', {
        'ticket':ticket,
        'messages_list':messages_list,
        'support_message_ids':support_message_ids,
        'form':form,
        'status_choices':SupportTicket.Status.choices,
        'is_support_agent':is_support_agent,
        'has_new_reply':bool(not is_support_agent and latest_message and _can_manage_support(latest_message.author)),
    })

@user_passes_test(lambda u:u.is_staff)
def dashboard(request):
    return render(request,'portal/dashboard.html',{'students':get_user_model().objects.filter(is_staff=False).count(),'posts':Post.objects.count(),'reports':Report.objects.count(),'resources':Resource.objects.count(),'subjects':Subject.objects.count(),'attempts':Attempt.objects.count(),'pending_reviews':Attempt.objects.filter(reviewed=False).count(),'pending_topups':WalletTopUp.objects.filter(status=WalletTopUp.Status.PENDING).count(),'open_support_tickets':SupportTicket.objects.exclude(status=SupportTicket.Status.RESOLVED).count()})

@user_passes_test(lambda u:u.is_staff)
def team_structure(request):
    return render(request, 'portal/team_structure.html')

@login_required
@user_passes_test(lambda u:u.is_superuser)
def manage_team_members(request):
    if request.method=='POST' and 'remove_membership' in request.POST:
        membership=get_object_or_404(TeamMembership,pk=request.POST.get('remove_membership'))
        removed_name=membership.user.get_full_name() or membership.user.username
        removed_department=membership.get_department_display()
        membership.delete()
        messages.success(request,f'تم إزالة {removed_name} من قسم {removed_department}.')
        return redirect('manage_team_members')
    form=TeamMembershipForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        membership=TeamMembership.objects.create(user=form.cleaned_data['account'],department=form.cleaned_data['department'],assigned_by=request.user)
        messages.success(request,f'تم تعيين {membership.user.get_full_name() or membership.user.username} في قسم {membership.get_department_display()}.')
        return redirect('manage_team_members')
    memberships=TeamMembership.objects.select_related('user','assigned_by')
    return render(request,'portal/manage_team_members.html',{'form':form,'memberships':memberships})

@login_required
@user_passes_test(lambda u:u.is_superuser)
def review_wallet_topups(request):
    pending=WalletTopUp.objects.filter(status=WalletTopUp.Status.PENDING).select_related('user').order_by('created_at')
    return render(request,'portal/wallet_reviews.html',{'pending':pending})

@login_required
@require_POST
@user_passes_test(lambda u:u.is_superuser)
def review_wallet_topup(request, topup_id):
    action=request.POST.get('action')
    if action not in {'approve','reject'}:
        messages.error(request,'اختار إجراء مراجعة صحيح.')
        return redirect('wallet_reviews')
    with transaction.atomic():
        topup=get_object_or_404(WalletTopUp.objects.select_for_update(),pk=topup_id)
        if topup.status != WalletTopUp.Status.PENDING:
            messages.info(request,'طلب الشحن اتراجع قبل كده.')
        elif action=='approve':
            profile,_=Profile.objects.get_or_create(user=topup.user)
            profile=Profile.objects.select_for_update().get(pk=profile.pk)
            profile.wallet_balance += topup.amount
            profile.save(update_fields=['wallet_balance'])
            topup.status=WalletTopUp.Status.APPROVED
            topup.reviewed_by=request.user
            topup.reviewed_at=timezone.now()
            topup.save(update_fields=['status','reviewed_by','reviewed_at'])
            messages.success(request,f'تم اعتماد شحن {topup.amount} جنيه لحساب {topup.user.username}.')
        else:
            topup.status=WalletTopUp.Status.REJECTED
            topup.reviewed_by=request.user
            topup.reviewed_at=timezone.now()
            topup.save(update_fields=['status','reviewed_by','reviewed_at'])
            messages.success(request,'تم رفض طلب الشحن.')
    return redirect('wallet_reviews')

@login_required
@user_passes_test(lambda u:u.is_superuser)
def manage_accounts(request):
    query=request.GET.get('q','').strip()
    accounts=get_user_model().objects.exclude(is_superuser=True).order_by('-date_joined')
    if query:
        accounts=accounts.filter(Q(username__icontains=query)|Q(first_name__icontains=query)|Q(email__icontains=query)|Q(profile__phone_number__icontains=query)).distinct()
    accounts=list(accounts[:100])
    for account in accounts:
        Profile.objects.get_or_create(user=account)
    return render(request,'portal/manage_accounts.html',{'accounts':accounts,'query':query})

@login_required
@require_POST
@user_passes_test(lambda u:u.is_superuser)
def toggle_account_status(request, user_id):
    account=get_object_or_404(get_user_model().objects.exclude(is_superuser=True),pk=user_id)
    account.is_active=not account.is_active
    account.save(update_fields=['is_active'])
    messages.success(request, f'تم {"تفعيل" if account.is_active else "إيقاف"} حساب {account.username}.')
    return redirect('manage_accounts')

@login_required
@user_passes_test(lambda u:u.is_superuser)
def manage_user_subjects(request, user_id):
    account=get_object_or_404(get_user_model().objects.exclude(is_superuser=True),pk=user_id)
    if request.method=='POST':
        subject=get_object_or_404(Subject,pk=request.POST.get('subject_id'),price_egp__gt=0)
        purchase,created=SubjectPurchase.objects.get_or_create(
            user=account,
            subject=subject,
            defaults={'amount_paid':0,'is_comped':True,'granted_by':request.user},
        )
        if created:
            messages.success(request,f'تم فتح مادة {subject.name} مجانًا لحساب {account.get_full_name() or account.username}.')
        elif purchase.is_comped:
            messages.info(request,'المادة مفتوحة لهذا الطالب بالفعل عن طريق الإدارة.')
        else:
            messages.info(request,'الطالب اشترى هذه المادة بالفعل؛ وصوله إليها مفعّل.')
        return redirect('manage_user_subjects',user_id=account.id)
    subjects=Subject.objects.filter(price_egp__gt=0).order_by('order','name')
    purchases={item.subject_id:item for item in SubjectPurchase.objects.filter(user=account,subject__in=subjects).select_related('granted_by')}
    subject_rows=[{'subject':subject,'purchase':purchases.get(subject.id)} for subject in subjects]
    return render(request,'portal/manage_user_subjects.html',{'account':account,'subject_rows':subject_rows})

@login_required
@user_passes_test(lambda u:u.is_superuser)
def administrators(request):
    form=AdminGrantForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        username=form.cleaned_data['username'].strip()
        account=get_user_model().objects.filter(username__iexact=username).first()
        if not account:
            messages.error(request,'الحساب غير موجود. خلي الشخص ينشئ حسابًا أولًا.')
        elif account.is_superuser:
            messages.info(request,'هذا الحساب لديه صلاحيات مدير بالفعل.')
        else:
            account.is_staff=True
            account.is_superuser=True
            account.save(update_fields=['is_staff','is_superuser'])
            messages.success(request,f'تم تعيين {account.username} مديرًا كامل الصلاحيات.')
        return redirect('administrators')
    admins=get_user_model().objects.filter(is_superuser=True).order_by('username')
    return render(request,'portal/administrators.html',{'form':form,'admins':admins})

@login_required
@require_POST
@user_passes_test(lambda u:u.is_superuser)
def revoke_administrator(request, user_id):
    account=get_object_or_404(get_user_model(),pk=user_id,is_superuser=True)
    if account.pk==request.user.pk:
        messages.error(request,'ما ينفعش تلغي صلاحيات حسابك الحالي من هنا.')
    elif get_user_model().objects.filter(is_superuser=True).count()<=1:
        messages.error(request,'لازم يفضل فيه مدير كامل الصلاحيات واحد على الأقل.')
    else:
        account.is_superuser=False
        account.is_staff=False
        account.save(update_fields=['is_staff','is_superuser'])
        messages.success(request,f'تم إلغاء صلاحيات المدير {account.username}.')
    return redirect('administrators')
