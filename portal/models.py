from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.core.exceptions import ValidationError
from django.db import models
from PIL import Image, UnidentifiedImageError

def validate_avatar_size(upload):
    if upload.size > 3 * 1024 * 1024:
        raise ValidationError('الحد الأقصى لحجم الصورة 3 ميغابايت.')

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, related_name='profile', on_delete=models.CASCADE)
    avatar = models.ImageField(upload_to='avatars/%Y/%m/', blank=True, validators=[FileExtensionValidator(['jpg','jpeg','png','webp']), validate_avatar_size])
    def __str__(self): return f'ملف {self.user.username}'

def validate_pdf(upload):
    if upload.size > 10 * 1024 * 1024:
        raise ValidationError('الحد الأقصى لحجم الملف 10 ميغابايت.')
    pos = upload.tell() if hasattr(upload, 'tell') else 0
    header = upload.read(5)
    if hasattr(upload, 'seek'): upload.seek(pos)
    if header != b'%PDF-':
        raise ValidationError('يجب أن يكون الملف PDF صالحًا.')

def validate_post_image(upload):
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError('الحد الأقصى لحجم الصورة 5 ميغابايت.')
    try:
        image=Image.open(upload)
        image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError('ملف الصورة غير صالح.')
    finally:
        if hasattr(upload,'seek'): upload.seek(0)

class Subject(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=24, default='✦')
    accent = models.CharField(max_length=20, default='#d6ad5c')
    order = models.PositiveSmallIntegerField(default=0)
    is_official = models.BooleanField(default=False)
    def __str__(self): return self.name

class Unit(models.Model):
    subject = models.ForeignKey(Subject, related_name='units', on_delete=models.CASCADE)
    title = models.CharField(max_length=180)
    order = models.PositiveSmallIntegerField(default=0)
    def __str__(self): return self.title

class Lesson(models.Model):
    unit = models.ForeignKey(Unit, related_name='lessons', on_delete=models.CASCADE)
    title = models.CharField(max_length=180)
    summary = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    def __str__(self): return self.title

class Resource(models.Model):
    TYPES = [('textbook','الكتاب المدرسي'),('assessment','كتاب التقييمات'),('explanation','شرح'),('summary','ملخص'),('homework','واجب'),('exam','امتحان')]
    subject = models.ForeignKey(Subject, related_name='resources', on_delete=models.CASCADE)
    lesson = models.ForeignKey(Lesson, null=True, blank=True, related_name='resources', on_delete=models.SET_NULL)
    title = models.CharField(max_length=180)
    kind = models.CharField(max_length=20, choices=TYPES, default='summary')
    file = models.FileField(upload_to='resources/%Y/%m/', blank=True, validators=[FileExtensionValidator(['pdf']), validate_pdf])
    body = models.TextField(blank=True)
    is_official = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.title

class ResourcePreview(models.Model):
    resource = models.ForeignKey(Resource, related_name='previews', on_delete=models.CASCADE)
    page_number = models.PositiveSmallIntegerField()
    image = models.ImageField(upload_to='resources/previews/%Y/%m/')
    class Meta:
        ordering = ['page_number']
        unique_together = [('resource','page_number')]
    def __str__(self): return f'{self.resource.title} · {self.page_number}'

class Post(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='posts', on_delete=models.CASCADE)
    body = models.TextField(max_length=3000, blank=True)
    image = models.ImageField(upload_to='community/images/%Y/%m/', blank=True, validators=[FileExtensionValidator(['jpg','jpeg','png','webp']), validate_post_image])
    pdf = models.FileField(upload_to='community/pdfs/%Y/%m/', blank=True, validators=[FileExtensionValidator(['pdf']), validate_pdf])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return f'{self.author}: {self.body[:45]}'

class Comment(models.Model):
    post = models.ForeignKey(Post, related_name='comments', on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    parent = models.ForeignKey('self', null=True, blank=True, related_name='replies', on_delete=models.CASCADE)
    body = models.CharField(max_length=1200)
    created_at = models.DateTimeField(auto_now_add=True)

class Like(models.Model):
    post = models.ForeignKey(Post, related_name='likes', on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    class Meta: unique_together = [('post','user')]

class Report(models.Model):
    post = models.ForeignKey(Post, related_name='reports', on_delete=models.CASCADE)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: unique_together = [('post','reporter')]

class Exam(models.Model):
    KINDS = [('homework','واجب'),('exam','امتحان')]
    subject = models.ForeignKey(Subject, related_name='exams', on_delete=models.CASCADE)
    lesson = models.ForeignKey(Lesson, null=True, blank=True, related_name='exams', on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, choices=KINDS, default='exam')
    title = models.CharField(max_length=180)
    instructions = models.TextField(blank=True)
    duration_minutes = models.PositiveSmallIntegerField(default=30, help_text='اكتب 0 للواجب غير المحدد بوقت')
    allow_retake = models.BooleanField(default=True)
    is_published = models.BooleanField(default=False)
    def __str__(self): return self.title

class Question(models.Model):
    TYPES = [('mcq','اختيار من متعدد'),('written','إجابة كتابية')]
    exam = models.ForeignKey(Exam, related_name='questions', on_delete=models.CASCADE)
    question_type = models.CharField(max_length=10, choices=TYPES, default='mcq')
    prompt = models.CharField(max_length=800)
    option_a = models.CharField(max_length=300, blank=True); option_b = models.CharField(max_length=300, blank=True)
    option_c = models.CharField(max_length=300, blank=True); option_d = models.CharField(max_length=300, blank=True)
    correct = models.CharField(max_length=1, choices=[('a','أ'),('b','ب'),('c','ج'),('d','د')], blank=True)
    points = models.PositiveSmallIntegerField(default=1)
    explanation = models.TextField(blank=True)
    answer_guide = models.TextField(blank=True, help_text='إجابة استرشادية للمدرس، لا تظهر للطالب.')
    def choice_text(self, key):
        return {'a':self.option_a,'b':self.option_b,'c':self.option_c,'d':self.option_d}.get(key, '')

class Attempt(models.Model):
    exam = models.ForeignKey(Exam, related_name='attempts', on_delete=models.CASCADE)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='attempts', on_delete=models.CASCADE)
    score = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField(default=0)
    is_complete = models.BooleanField(default=False)
    reviewed = models.BooleanField(default=True)
    teacher_feedback = models.TextField(blank=True)
    completed_at = models.DateTimeField(auto_now_add=True)

class AttemptAnswer(models.Model):
    attempt = models.ForeignKey(Attempt, related_name='answers', on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected = models.CharField(max_length=1, blank=True)
    response = models.TextField(blank=True)
    is_correct = models.BooleanField(null=True, blank=True)
    points_awarded = models.PositiveSmallIntegerField(null=True, blank=True)
    teacher_feedback = models.TextField(blank=True)
    @property
    def selected_text(self): return self.question.choice_text(self.selected) if self.selected else 'لم تجب'
    @property
    def correct_text(self): return self.question.choice_text(self.question.correct)

class LessonProgress(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='lesson_progress', on_delete=models.CASCADE)
    lesson = models.ForeignKey(Lesson, related_name='progress', on_delete=models.CASCADE)
    completed_at = models.DateTimeField(auto_now_add=True)
    class Meta: unique_together = [('student','lesson')]

class Announcement(models.Model):
    title = models.CharField(max_length=180)
    body = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
