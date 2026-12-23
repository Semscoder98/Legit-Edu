from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Profile


class StudentRegistrationForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=60,
        required=True,
        label='First Name',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'e.g. Amina', 'autocomplete': 'given-name'}),
    )
    last_name = forms.CharField(
        max_length=60,
        required=True,
        label='Last Name',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'e.g. Adeyemi', 'autocomplete': 'family-name'}),
    )
    username = forms.CharField(
        max_length=40,
        required=True,
        label='Username',
        help_text='Letters, digits, and @/./+/-/_ only.',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'Choose a unique username', 'autocomplete': 'username'}),
    )
    email = forms.EmailField(
        required=True,
        label='Email Address',
        widget=forms.EmailInput(attrs={'class': 'adm-input', 'placeholder': 'student@example.com', 'autocomplete': 'email'}),
    )
    target_exam = forms.ChoiceField(
        required=False,
        label='Exam Focus',
        choices=Profile.TARGET_EXAM_CHOICES,
        initial='jamb',
        widget=forms.Select(attrs={'class': 'adm-select'}),
    )
    target_institution = forms.CharField(
        max_length=160,
        required=False,
        label='Target School',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'Optional (e.g. UNILAG, LASU)'}),
    )
    intended_course = forms.CharField(
        max_length=160,
        required=False,
        label='Intended Course',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'Optional (e.g. Computer Science)'}),
    )

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'username', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({
            'class': 'adm-input',
            'placeholder': 'Create a strong password (min 8 chars)',
            'autocomplete': 'new-password',
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'adm-input',
            'placeholder': 'Re-enter your password',
            'autocomplete': 'new-password',
        })

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists. Please sign in instead.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['first_name'].strip()
        user.last_name = self.cleaned_data['last_name'].strip()
        user.email = self.cleaned_data['email'].strip().lower()
        if commit:
            user.save()
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.target_exam = self.cleaned_data.get('target_exam') or 'jamb'
            profile.target_institution = (self.cleaned_data.get('target_institution') or '').strip()
            profile.intended_course = (self.cleaned_data.get('intended_course') or '').strip()
            profile.save()
        return user


class StudentLoginForm(forms.Form):
    identifier = forms.CharField(
        label='Username or Email Address',
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'adm-input',
            'placeholder': 'Enter your username or email',
            'autocomplete': 'username',
            'autofocus': True,
        }),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'adm-input',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        }),
    )
    remember_me = forms.BooleanField(
        required=False,
        initial=True,
        label='Keep me signed in on this device',
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        identifier = (cleaned.get('identifier') or '').strip()
        password = cleaned.get('password') or ''

        if identifier and password:
            username_to_auth = identifier
            if '@' in identifier:
                matched_user = User.objects.filter(email__iexact=identifier).first()
                if matched_user:
                    username_to_auth = matched_user.username
            user = authenticate(self.request, username=username_to_auth, password=password)
            if user is None:
                raise forms.ValidationError(
                    'Invalid username/email or password. Please check your credentials and try again.'
                )
            if not user.is_active:
                raise forms.ValidationError('This account is currently inactive. Please contact LegitEdu support.')
            self.user_cache = user
        return cleaned

    def get_user(self):
        return self.user_cache


class StudentProfileUpdateForm(forms.Form):
    first_name = forms.CharField(
        max_length=60,
        required=True,
        label='First Name',
        widget=forms.TextInput(attrs={'class': 'adm-input'}),
    )
    last_name = forms.CharField(
        max_length=60,
        required=True,
        label='Last Name',
        widget=forms.TextInput(attrs={'class': 'adm-input'}),
    )
    email = forms.EmailField(
        required=True,
        label='Email Address',
        widget=forms.EmailInput(attrs={'class': 'adm-input'}),
    )
    phone_number = forms.CharField(
        max_length=25,
        required=False,
        label='Phone Number (Optional)',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'e.g. +234 80...'}),
    )
    target_exam = forms.ChoiceField(
        required=False,
        label='Primary Exam Focus',
        choices=Profile.TARGET_EXAM_CHOICES,
        widget=forms.Select(attrs={'class': 'adm-select'}),
    )
    target_institution = forms.CharField(
        max_length=160,
        required=False,
        label='Target Institution',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'e.g. UNILAG, LASU, OAU'}),
    )
    intended_course = forms.CharField(
        max_length=160,
        required=False,
        label='Intended Course',
        widget=forms.TextInput(attrs={'class': 'adm-input', 'placeholder': 'e.g. Computer Science'}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        profile, _ = Profile.objects.get_or_create(user=user)
        initial = kwargs.pop('initial', {})
        initial.setdefault('first_name', user.first_name)
        initial.setdefault('last_name', user.last_name)
        initial.setdefault('email', user.email)
        initial.setdefault('phone_number', profile.phone_number)
        initial.setdefault('target_exam', profile.target_exam or 'jamb')
        initial.setdefault('target_institution', profile.target_institution)
        initial.setdefault('intended_course', profile.intended_course)
        super().__init__(*args, initial=initial, **kwargs)

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('Another account already uses this email address.')
        return email

    def save(self):
        self.user.first_name = self.cleaned_data['first_name'].strip()
        self.user.last_name = self.cleaned_data['last_name'].strip()
        self.user.email = self.cleaned_data['email'].strip().lower()
        self.user.save(update_fields=['first_name', 'last_name', 'email'])

        profile, _ = Profile.objects.get_or_create(user=self.user)
        profile.phone_number = (self.cleaned_data.get('phone_number') or '').strip()
        profile.target_exam = self.cleaned_data.get('target_exam') or 'jamb'
        profile.target_institution = (self.cleaned_data.get('target_institution') or '').strip()
        profile.intended_course = (self.cleaned_data.get('intended_course') or '').strip()
        profile.save()
        return self.user
