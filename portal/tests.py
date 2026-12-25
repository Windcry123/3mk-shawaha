from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
import re
from .models import Subject, Unit, Lesson, Post, Comment, Like, Report, Exam, Question, Attempt, LessonProgress

class PaidContentTests(TestCase):
    def test_paid_files_are_not_in_public_static_folder(self):
        for folder in ('english','programming-3d'):
            self.assertFalse((settings.BASE_DIR / 'static' / 'portal' / folder).exists())
        self.assertTrue((settings.BASE_DIR / 'portal' / 'private_assets' / 'english' / 'unit1-preview.html').is_file())

class PlatformFlowsTests(TestCase):
    def setUp(self):
        self.student=User.objects.create_user(username='student1',password='SafePass!382',first_name='طالب',email='student@example.test')
        self.subject=Subject.objects.create(name='اللغة العربية',slug='arabic')

    def test_registration_and_login(self):
        response=self.client.post(reverse('signup'),{'first_name':'طالبة','username':'student2','email':'two@example.test','password1':'StudySafe!982','password2':'StudySafe!982'})
        self.assertRedirects(response,reverse('home'))
        self.assertTrue(User.objects.filter(username='student2').exists())
        self.client.logout()
        self.assertTrue(self.client.login(username='student2',password='StudySafe!982'))

    def test_password_reset_email_link_changes_password(self):
        response=self.client.post(reverse('password_reset'),{'email':self.student.email})
        self.assertRedirects(response,reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox),1)
        reset_path=re.search(r'http://testserver(/password-reset/[^\s]+)',mail.outbox[0].body).group(1)
        response=self.client.get(reset_path,follow=True)
        self.assertEqual(response.status_code,200)
        response=self.client.post(response.request['PATH_INFO'],{'new_password1':'FreshPass!826','new_password2':'FreshPass!826'})
        self.assertRedirects(response,reverse('password_reset_complete'))
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password('FreshPass!826'))

    def test_public_pages_render(self):
        self.assertEqual(self.client.get(reverse('home')).status_code,200)
        self.assertEqual(self.client.get(reverse('community')).status_code,200)
        self.assertEqual(self.client.get(reverse('subject',args=[self.subject.slug])).status_code,200)
        self.assertContains(self.client.get(reverse('home')),'مستقبلك يبدأ')

    def test_student_community_interactions_and_ownership(self):
        self.client.force_login(self.student)
        self.client.post(reverse('create_post'),{'body':'كيف أراجع الدرس؟'})
        post=Post.objects.get(author=self.student)
        self.client.post(reverse('comment_post',args=[post.id]),{'body':'راجع الملخص أولًا'})
        self.client.post(reverse('like_post',args=[post.id]))
        self.client.post(reverse('report_post',args=[post.id]),{'reason':'مراجعة'})
        self.assertEqual(Comment.objects.filter(post=post).count(),1)
        self.assertTrue(Like.objects.filter(post=post,user=self.student).exists())
        self.assertTrue(Report.objects.filter(post=post,reporter=self.student).exists())
        self.assertEqual(self.client.post(reverse('delete_post',args=[post.id])).status_code,302)
        self.assertFalse(Post.objects.filter(pk=post.id).exists())

    def test_exam_is_graded_and_result_is_private_to_student(self):
        exam=Exam.objects.create(subject=self.subject,title='اختبار تجريبي',duration_minutes=20,is_published=True)
        question=Question.objects.create(exam=exam,prompt='سؤال',option_a='خطأ',option_b='صحيح',correct='b')
        self.client.force_login(self.student)
        page=self.client.get(reverse('take_exam',args=[exam.id]))
        self.assertEqual(page.status_code,200)
        result=self.client.post(reverse('take_exam',args=[exam.id]),{f'q{question.id}':'b'})
        attempt=Attempt.objects.get(student=self.student,exam=exam)
        self.assertEqual(attempt.score,1)
        self.assertRedirects(result,reverse('exam_result',args=[attempt.id]))
        stranger=User.objects.create_user(username='stranger',password='SafePass!382')
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(reverse('exam_result',args=[attempt.id])).status_code,404)

    def test_progress_and_profile(self):
        unit=Unit.objects.create(subject=self.subject,title='الوحدة الأولى')
        lesson=Lesson.objects.create(unit=unit,title='الدرس الأول')
        self.client.force_login(self.student)
        self.client.post(reverse('complete_lesson',args=[lesson.id]))
        self.assertTrue(LessonProgress.objects.filter(student=self.student,lesson=lesson).exists())
        self.assertEqual(self.client.get(reverse('profile')).status_code,200)

    def test_admin_dashboard_denies_students(self):
        self.client.force_login(self.student)
        response=self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code,302)
