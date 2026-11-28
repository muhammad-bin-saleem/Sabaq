from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from accounts.models import User

from .models import Announcement, Assignment, Department, Program, StudentProfile, TeacherProfile


# ---------- login ----------
class LoginForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.approval_status == User.PENDING:
            raise ValidationError('Your account is waiting for admin approval. '
                                  'Please try again after you are approved.', code='pending')
        if user.approval_status == User.REJECTED:
            raise ValidationError('Your registration was not approved. Please contact the university office.',
                                  code='rejected')


# ---------- sign-up ----------
class SignupForm(UserCreationForm):
    role = forms.ChoiceField(choices=[('student', 'Student'), ('teacher', 'Teacher')], initial='student',
                             widget=forms.RadioSelect)
    first_name = forms.CharField(max_length=60, label='First name')
    last_name = forms.CharField(max_length=60, label='Last name')
    email = forms.EmailField()
    phone = forms.CharField(max_length=20, required=False)
    # student
    roll_no = forms.CharField(max_length=30, required=False, label='Roll number')
    program = forms.ModelChoiceField(Program.objects.all(), required=False, empty_label='Select program')
    semester_no = forms.IntegerField(min_value=1, max_value=12, required=False, label='Current semester')
    # teacher
    department = forms.ModelChoiceField(Department.objects.all(), required=False, empty_label='Select department')
    teacher_code = forms.CharField(required=False, label='Teacher registration code',
                                   help_text='Given to you by the university admin office.')

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'phone')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].help_text = 'Letters and numbers only, no spaces.'
        self.fields['password1'].help_text = 'At least 8 characters. Not a common password.'
        self.fields['password2'].help_text = ''

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        data = super().clean()
        role = data.get('role')
        if role == 'student':
            for f in ('roll_no', 'program', 'semester_no'):
                if not data.get(f):
                    self.add_error(f, 'Required for students.')
            roll = data.get('roll_no')
            if roll and StudentProfile.objects.filter(roll_no__iexact=roll).exists():
                self.add_error('roll_no', 'This roll number is already registered.')
        elif role == 'teacher':
            if not data.get('department'):
                self.add_error('department', 'Required for teachers.')
            code = (data.get('teacher_code') or '').strip()
            if code != settings.TEACHER_SIGNUP_CODE:
                self.add_error('teacher_code', 'Invalid registration code. Ask the admin office for the code.')
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data['role']
        user.phone = self.cleaned_data.get('phone', '')
        needs = user.role == User.TEACHER or settings.STUDENT_NEEDS_APPROVAL
        user.approval_status = User.PENDING if needs else User.APPROVED
        user.save()
        if user.role == User.STUDENT:
            StudentProfile.objects.create(user=user, roll_no=self.cleaned_data['roll_no'].strip(),
                                          program=self.cleaned_data['program'],
                                          semester_no=self.cleaned_data['semester_no'])
        else:
            TeacherProfile.objects.create(user=user, department=self.cleaned_data['department'])
        return user


# ---------- teacher content forms ----------
class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ['title', 'description', 'due_date', 'max_marks']
        widgets = {'due_date': forms.DateInput(attrs={'type': 'date'}),
                   'description': forms.Textarea(attrs={'rows': 5})}


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ['title', 'body']
        widgets = {'body': forms.Textarea(attrs={'rows': 5})}


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone']
