from django.contrib import admin
from .models import Subject, Unit, Lesson, Resource, ResourcePreview, Post, Comment, Report, Exam, Question, Attempt, AttemptAnswer, LessonProgress, Announcement, Profile, WalletTopUp, SubjectPurchase, SupportTicket, SupportMessage

class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1
    fields = ('question_type','prompt','option_a','option_b','option_c','option_d','correct','points','explanation')
@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display=('title','kind','subject','lesson','duration_minutes','is_published')
    list_filter=('kind','is_published','subject')
    search_fields=('title','lesson__title')
    inlines=[QuestionInline]
class AttemptAnswerInline(admin.TabularInline):
    model=AttemptAnswer
    fields=('question','selected','response','is_correct','points_awarded','teacher_feedback')
    readonly_fields=('question','selected','response')
    extra=0
@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display=('exam','student','score','total','reviewed','completed_at')
    list_filter=('reviewed','exam__kind','exam__subject')
    search_fields=('student__username','student__first_name','exam__title')
    inlines=[AttemptAnswerInline]
@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    prepopulated_fields={'slug':('name',)}
    list_display=('name','slug','price_egp','order','is_official')
@admin.register(WalletTopUp)
class WalletTopUpAdmin(admin.ModelAdmin):
    list_display=('user','amount','channel','transfer_reference','status','created_at','reviewed_at')
    list_filter=('status','created_at')
    search_fields=('user__username','user__email','user__profile__phone_number','transfer_reference')
    readonly_fields=('user','amount','channel','transfer_reference','sender_mobile','status','created_at','reviewed_at','reviewed_by')
    def has_add_permission(self, request): return False
@admin.register(SubjectPurchase)
class SubjectPurchaseAdmin(admin.ModelAdmin):
    list_display=('user','subject','amount_paid','is_comped','granted_by','purchased_at')
    list_filter=('subject','is_comped','purchased_at')
    search_fields=('user__username','subject__name')
class SupportMessageInline(admin.TabularInline):
    model = SupportMessage
    extra = 0
    readonly_fields = ('author','body','created_at')
    can_delete = False
@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('id','title','student','category','status','assigned_to','updated_at')
    list_filter = ('status','category','created_at')
    search_fields = ('title','student__username','student__profile__phone_number')
    inlines = [SupportMessageInline]
    readonly_fields = ('student','created_at','updated_at')
admin.site.register([Unit,Lesson,Resource,ResourcePreview,Post,Comment,Report,LessonProgress,Announcement,Profile])
