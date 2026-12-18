from django.contrib import admin
from .models import Subject, Unit, Lesson, Resource, ResourcePreview, Post, Comment, Report, Exam, Question, Attempt, AttemptAnswer, LessonProgress, Announcement, Profile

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
class SubjectAdmin(admin.ModelAdmin): prepopulated_fields={'slug':('name',)}
admin.site.register([Unit,Lesson,Resource,ResourcePreview,Post,Comment,Report,LessonProgress,Announcement,Profile])
