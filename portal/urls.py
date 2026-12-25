from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy
from django.urls import path
from . import views
from .forms import PortalAuthenticationForm, PortalPasswordResetForm, PortalSetPasswordForm

urlpatterns=[
 path('subjects/',views.subjects_index,name='subjects_index'),
 path('',views.home,name='home'),path('signup/',views.signup,name='signup'),
 path('support/',views.support_center,name='support'),path('support/<int:ticket_id>/',views.support_ticket,name='support_ticket'),
 path('manage/team/',views.team_structure,name='team_structure'),
 path('manage/team/assign/',views.manage_team_members,name='manage_team_members'),
 path('wallet/',views.wallet,name='wallet'),path('wallet/topup/',views.start_wallet_topup,name='start_wallet_topup'),path('manage/wallet/',views.review_wallet_topups,name='wallet_reviews'),path('manage/wallet/<int:topup_id>/',views.review_wallet_topup,name='review_wallet_topup'),path('subjects/<slug:slug>/purchase/',views.purchase_subject,name='purchase_subject'),path('manage/accounts/',views.manage_accounts,name='manage_accounts'),path('manage/accounts/<int:user_id>/toggle/',views.toggle_account_status,name='toggle_account_status'),path('manage/accounts/<int:user_id>/subjects/',views.manage_user_subjects,name='manage_user_subjects'),
 path('login/',auth_views.LoginView.as_view(template_name='portal/form_page.html',authentication_form=PortalAuthenticationForm,extra_context={'title':'تسجيل الدخول','submit':'دخول'}),name='login'),path('logout/',auth_views.LogoutView.as_view(),name='logout'),
 path('password-reset/',auth_views.PasswordResetView.as_view(template_name='portal/form_page.html',form_class=PortalPasswordResetForm,email_template_name='registration/password_reset_email.html',subject_template_name='registration/password_reset_subject.txt',success_url=reverse_lazy('password_reset_done'),extra_context={'title':'استعادة كلمة المرور','submit':'إرسال رابط الاستعادة'}),name='password_reset'),
 path('password-reset/done/',auth_views.PasswordResetDoneView.as_view(template_name='portal/password_reset_done.html'),name='password_reset_done'),
 path('password-reset/<uidb64>/<token>/',auth_views.PasswordResetConfirmView.as_view(template_name='portal/password_reset_confirm.html',form_class=PortalSetPasswordForm,success_url=reverse_lazy('password_reset_complete')),name='password_reset_confirm'),
 path('password-reset/complete/',auth_views.PasswordResetCompleteView.as_view(template_name='portal/password_reset_complete.html'),name='password_reset_complete'),
 path('subjects/<slug:slug>/',views.subject_detail,name='subject'),path('english/units/<int:unit_order>/',views.english_unit_detail,name='english_unit'),path('english/units/<int:unit_order>/content/',views.english_unit_content,name='english_unit_content'),path('lessons/<int:lesson_id>/',views.lesson_detail,name='lesson'),path('programming/3d/',views.programming_3d,name='programming_3d'),path('programming/assess/<int:unit_order>/<int:lesson_order>/<str:kind>/',views.programming_assessment,name='programming_assessment'),path('resources/<int:resource_id>/file/',views.resource_file,name='resource_file'),path('resources/<int:resource_id>/pages/<int:page_number>/',views.resource_preview,name='resource_preview'),path('community/',views.community,name='community'),path('posts/<int:post_id>/attachments/<str:kind>/',views.community_attachment,name='community_attachment'),path('posts/new/',views.create_post,name='create_post'),
 path('posts/<int:post_id>/comment/',views.comment_post,name='comment_post'),path('posts/<int:post_id>/like/',views.like_post,name='like_post'),path('posts/<int:post_id>/delete/',views.delete_post,name='delete_post'),path('posts/<int:post_id>/report/',views.report_post,name='report_post'),
 path('exams/',views.exams,name='exams'),path('exams/<int:exam_id>/take/',views.take_exam,name='take_exam'),path('attempts/<int:attempt_id>/',views.exam_result,name='exam_result'),
 path('manage/attempts/',views.pending_reviews,name='pending_reviews'),path('manage/attempts/<int:attempt_id>/grade/',views.grade_attempt,name='grade_attempt'),
 path('manage/administrators/',views.administrators,name='administrators'),path('manage/administrators/<int:user_id>/revoke/',views.revoke_administrator,name='revoke_administrator'),
 path('progress/',views.progress,name='progress'),path('lessons/<int:lesson_id>/complete/',views.complete_lesson,name='complete_lesson'),path('profile/',views.profile,name='profile'),path('manage/',views.dashboard,name='dashboard'),
]
