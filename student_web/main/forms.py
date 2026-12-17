from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm

from .models import Course, Student


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ['first_name', 'last_name', 'email', 'phone', 'courses', 'status']
        widgets = {
            'courses': forms.SelectMultiple(attrs={'size': 5}),
        }


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ['name', 'code', 'description']


class ProfileForm(forms.ModelForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = get_user_model()
        fields = ['username', 'email']

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        user_model = get_user_model()
        duplicate = user_model._default_manager.filter(email__iexact=email).exclude(
            pk=self.instance.pk,
        )
        if duplicate.exists():
            raise forms.ValidationError('This email address is already in use.')
        return email


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'autocomplete': 'email'}),
    )


class PasswordResetCodeForm(forms.Form):
    code = forms.RegexField(
        regex=r'^\d{6}$',
        min_length=6,
        max_length=6,
        widget=forms.TextInput(
            attrs={
                'autocomplete': 'one-time-code',
                'inputmode': 'numeric',
                'maxlength': '6',
                'placeholder': '6-digit code',
            },
        ),
    )
