from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Post, Comment, Profile

class SignUpForm(UserCreationForm):
    first_name = forms.CharField(label='الاسم', max_length=150)
    email = forms.EmailField(label='البريد الإلكتروني')
    class Meta:
        model = User
        fields = ('first_name','username','email','password1','password2')
        labels = {'username':'اسم المستخدم','password1':'كلمة المرور','password2':'تأكيد كلمة المرور'}

class ProfileForm(forms.ModelForm):
    avatar = forms.ImageField(label='الصورة الشخصية', required=False)
    class Meta:
        model = User
        fields = ('first_name','email')
        labels = {'first_name':'الاسم','email':'البريد الإلكتروني'}
    def save(self, commit=True):
        user=super().save(commit=commit)
        profile,_=Profile.objects.get_or_create(user=user)
        if self.cleaned_data.get('avatar'):
            profile.avatar=self.cleaned_data['avatar']; profile.save()
        return user

class PostForm(forms.ModelForm):
    class Meta:
        model = Post; fields = ('body','image','pdf'); labels = {'body':'شارك سؤالًا أو فكرة مع زملائك','image':'صورة (اختياري)','pdf':'ملف PDF (اختياري)'}
        widgets = {'body':forms.Textarea(attrs={'rows':3,'placeholder':'إيه اللي بتذاكره النهارده؟','maxlength':3000})}
    def clean(self):
        cleaned=super().clean()
        if not (cleaned.get('body') or '').strip() and not cleaned.get('image') and not cleaned.get('pdf'):
            raise forms.ValidationError('اكتب منشورًا أو أرفق صورة أو ملف PDF.')
        return cleaned

class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment; fields = ('body',); labels = {'body':'اكتب تعليقك'}

class AdminGrantForm(forms.Form):
    username = forms.CharField(label='اسم المستخدم', max_length=150, widget=forms.TextInput(attrs={'class':'form-control','autocomplete':'off'}))
