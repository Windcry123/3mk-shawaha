from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.models import User
from django.db.models import Q
from decimal import Decimal
import re
from .models import Post, Comment, Profile, WalletTopUp, SupportTicket, SupportMessage, TeamMembership, Subject

class SignUpForm(UserCreationForm):
    first_name = forms.CharField(label='الاسم', max_length=150)
    username = forms.CharField(label='رقم الموبايل', max_length=11, widget=forms.TextInput(attrs={'inputmode':'tel','dir':'ltr','autocomplete':'tel','placeholder':'01xxxxxxxxx'}))
    email = forms.EmailField(label='البريد الإلكتروني', widget=forms.EmailInput(attrs={'dir':'ltr','autocomplete':'email'}))
    class Meta:
        model = User
        fields = ('first_name','username','email','password1','password2')
        labels = {'password1':'كلمة المرور','password2':'تأكيد كلمة المرور'}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].label = 'كلمة المرور'
        self.fields['password1'].help_text = 'يجب أن تتكون كلمة المرور من 8 أحرف على الأقل وألا تكون أرقامًا فقط.'
        self.fields['password1'].widget.attrs['autocomplete'] = 'new-password'
        self.fields['password2'].label = 'تأكيد كلمة المرور'
        self.fields['password2'].help_text = 'أعد إدخال نفس كلمة المرور للتأكيد.'
        self.fields['password2'].widget.attrs['autocomplete'] = 'new-password'
    def clean_username(self):
        phone = self.cleaned_data['username'].strip()
        if not re.fullmatch(r'01[0125]\d{8}', phone):
            raise forms.ValidationError('اكتب رقم موبايل مصري صحيح يبدأ بـ 010 أو 011 أو 012 أو 015.')
        return phone
    def save(self, commit=True):
        user=super().save(commit=commit)
        if commit:
            profile,_=Profile.objects.get_or_create(user=user)
            profile.phone_number=user.username
            profile.save(update_fields=['phone_number'])
        return user

class PortalAuthenticationForm(AuthenticationForm):
    username = forms.CharField(label='رقم الموبايل أو اسم المستخدم', widget=forms.TextInput(attrs={'autofocus':True,'autocomplete':'username'}))
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].label = 'كلمة المرور'
        self.fields['password'].widget.attrs['autocomplete'] = 'current-password'

class PortalPasswordResetForm(PasswordResetForm):
    email = forms.EmailField(label='البريد الإلكتروني', widget=forms.EmailInput(attrs={'dir':'ltr','autocomplete':'email'}))

class PortalSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].label = 'كلمة المرور الجديدة'
        self.fields['new_password1'].widget.attrs['autocomplete'] = 'new-password'
        self.fields['new_password2'].label = 'تأكيد كلمة المرور الجديدة'
        self.fields['new_password2'].widget.attrs['autocomplete'] = 'new-password'

class ProfileForm(forms.ModelForm):
    avatar = forms.ImageField(label='الصورة الشخصية', required=False)
    phone_number = forms.CharField(label='رقم الموبايل', required=False, max_length=11, widget=forms.TextInput(attrs={'inputmode':'tel','placeholder':'01xxxxxxxxx'}))
    class Meta:
        model = User
        fields = ('first_name','email')
        labels = {'first_name':'الاسم','email':'البريد الإلكتروني'}
    def save(self, commit=True):
        user=super().save(commit=commit)
        profile,_=Profile.objects.get_or_create(user=user)
        phone=self.cleaned_data.get('phone_number','').strip() or None
        profile.phone_number=phone
        if phone and user.username != phone:
            user.username=phone
            if commit: user.save(update_fields=['username'])
        if self.cleaned_data.get('avatar'):
            profile.avatar=self.cleaned_data['avatar']
        if commit: profile.save()
        return user
    def clean_phone_number(self):
        phone=self.cleaned_data.get('phone_number','').strip()
        if phone and not re.fullmatch(r'01[0125]\d{8}',phone):
            raise forms.ValidationError('اكتب رقم موبايل مصري صحيح.')
        if phone and Profile.objects.filter(phone_number=phone).exclude(user=self.instance).exists():
            raise forms.ValidationError('رقم الموبايل مرتبط بحساب آخر.')
        if phone and User.objects.filter(username=phone).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('رقم الموبايل مرتبط بحساب آخر.')
        return phone

class PostForm(forms.ModelForm):
    subject = forms.ModelChoiceField(label='المادة (اختياري)', queryset=Subject.objects.none(), required=False, widget=forms.Select(attrs={'class':'form-select'}))
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['subject'].queryset = Subject.objects.order_by('order','name')
    class Meta:
        model = Post; fields = ('subject','body','image','pdf'); labels = {'body':'شارك سؤالًا أو فكرة مع زملائك','image':'صورة (اختياري)','pdf':'ملف PDF (اختياري)'}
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

class WalletTopUpForm(forms.Form):
    amount = forms.DecimalField(
        label='مبلغ الشحن بالجنيه', min_value=Decimal('15.00'), max_value=Decimal('5000.00'),
        decimal_places=2, max_digits=7, initial=15,
        widget=forms.NumberInput(attrs={'class':'form-control','min':'15','max':'5000','step':'1'}),
    )
    channel = forms.ChoiceField(label='طريقة التحويل', choices=WalletTopUp.CHANNELS, widget=forms.Select(attrs={'class':'form-select'}))
    transfer_reference = forms.CharField(label='رقم العملية أو مرجع التحويل', max_length=120, widget=forms.TextInput(attrs={'class':'form-control','autocomplete':'off'}))
    mobile = forms.CharField(label='رقم المحفظة المُحوِّلة (اختياري)', required=False, max_length=15, widget=forms.TextInput(attrs={'class':'form-control','inputmode':'tel','placeholder':'01xxxxxxxxx'}))

    def clean_transfer_reference(self):
        reference = self.cleaned_data['transfer_reference'].strip()
        if WalletTopUp.objects.filter(transfer_reference=reference).exists():
            raise forms.ValidationError('رقم العملية مستخدم قبل كده.')
        return reference

    def clean_mobile(self):
        mobile = re.sub(r'[\s-]', '', self.cleaned_data.get('mobile', ''))
        if mobile and not re.fullmatch(r'01[0125]\d{8}', mobile):
            raise forms.ValidationError('اكتب رقم موبايل مصري صحيح يبدأ بـ 010 أو 011 أو 012 أو 015.')
        return mobile

class SupportTicketForm(forms.ModelForm):
    message = forms.CharField(
        label='اشرح المشكلة', max_length=4000,
        widget=forms.Textarea(attrs={'class':'form-control','rows':5,'placeholder':'اكتب ما الذي حدث، والخطوات التي قمت بها، وأي رسالة ظهرت لك.'}),
    )

    class Meta:
        model = SupportTicket
        fields = ('title','category')
        labels = {'title':'عنوان المشكلة','category':'نوع المشكلة'}
        widgets = {
            'title': forms.TextInput(attrs={'class':'form-control','maxlength':160,'placeholder':'مثال: لا أستطيع فتح امتحان الدرس'}),
            'category': forms.Select(attrs={'class':'form-select'}),
        }

    def clean_title(self):
        title = self.cleaned_data['title'].strip()
        if len(title) < 5:
            raise forms.ValidationError('اكتب عنوانًا يوضح المشكلة (٥ أحرف على الأقل).')
        return title

    def clean_message(self):
        message = self.cleaned_data['message'].strip()
        if len(message) < 10:
            raise forms.ValidationError('اشرح المشكلة بتفاصيل أكثر (١٠ أحرف على الأقل).')
        return message

class SupportMessageForm(forms.ModelForm):
    class Meta:
        model = SupportMessage
        fields = ('body',)
        labels = {'body':'اكتب ردك'}
        widgets = {'body':forms.Textarea(attrs={'class':'form-control','rows':4,'maxlength':4000,'placeholder':'اكتب رسالتك هنا…'})}

    def clean_body(self):
        body = self.cleaned_data['body'].strip()
        if len(body) < 2:
            raise forms.ValidationError('اكتب رسالة قبل الإرسال.')
        return body

class TeamMembershipForm(forms.Form):
    username = forms.CharField(label='رقم موبايل أو اسم مستخدم الحساب', max_length=150, widget=forms.TextInput(attrs={'class':'form-control','autocomplete':'off','placeholder':'مثال: 01xxxxxxxxx'}))
    department = forms.ChoiceField(label='القسم', choices=TeamMembership.Department.choices, widget=forms.Select(attrs={'class':'form-select'}))

    def clean(self):
        cleaned=super().clean()
        username=(cleaned.get('username') or '').strip()
        department=cleaned.get('department')
        account=User.objects.filter(Q(username__iexact=username)|Q(profile__phone_number=username)).exclude(is_superuser=True).distinct().first()
        if username and not account:
            self.add_error('username','مش لاقي حساب طالب أو عضو فريق بالرقم أو اسم المستخدم ده.')
        elif account and department and TeamMembership.objects.filter(user=account,department=department).exists():
            self.add_error('department','الشخص متعيّن في القسم ده بالفعل.')
        cleaned['account']=account
        return cleaned
