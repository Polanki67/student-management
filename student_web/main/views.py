import json
import logging
import secrets
import smtplib
from datetime import timedelta

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.hashers import check_password, make_password
from django.conf import settings
from django.core.mail import send_mail
from django.db import models
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_http_methods, require_POST
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .assistant import answer_question
from .forms import (
    CourseForm,
    PasswordChangeForm,
    PasswordResetCodeForm,
    PasswordResetRequestForm,
    ProfileForm,
    SetPasswordForm,
    StudentForm,
)
from .models import Course, PasswordResetOTP, Student


logger = logging.getLogger(__name__)
OTP_EXPIRY = timedelta(minutes=10)
OTP_RESEND_COOLDOWN = timedelta(seconds=60)
OTP_SEND_WINDOW = timedelta(hours=1)
OTP_MAX_SENDS_PER_WINDOW = 5
OTP_MAX_ATTEMPTS = 5
PASSWORD_RESET_SESSION_KEY = 'password_reset_user_id'
PASSWORD_RESET_VERIFIED_AT_SESSION_KEY = 'password_reset_verified_at'
PASSWORD_RESET_DEV_CODE_SESSION_KEY = 'password_reset_dev_code'
CONSOLE_EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'


def _development_email_mode():
    return settings.DEBUG and settings.EMAIL_BACKEND == CONSOLE_EMAIL_BACKEND


@staff_member_required
def dashboard(request):
    context = {
        'total_students': Student.objects.count(),
        'active_students': Student.objects.filter(status=Student.Status.ACTIVE).count(),
        'inactive_students': Student.objects.filter(status=Student.Status.INACTIVE).count(),
        'total_courses': Course.objects.count(),
        'recent_students': Student.objects.order_by('-created_at')[:5],
    }
    return render(request, 'main/dashboard.html', context)


@staff_member_required
@require_POST
def school_assistant(request):
    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Send a valid chat message.'}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({'error': 'Send a valid chat message.'}, status=400)

    question = payload.get('message')
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({'error': 'Type a question before sending.'}, status=400)
    if len(question) > 300:
        return JsonResponse({'error': 'Please keep questions under 300 characters.'}, status=400)

    return JsonResponse({'answer': answer_question(question.strip())})


@staff_member_required
def profile(request):
    profile_post = request.method == 'POST' and 'save_profile' in request.POST
    password_post = request.method == 'POST' and 'change_password' in request.POST
    profile_form = ProfileForm(
        request.POST if profile_post else None,
        instance=request.user,
        prefix='profile',
    )
    password_form = PasswordChangeForm(
        request.user,
        request.POST if password_post else None,
        prefix='password',
    )

    if profile_post and profile_form.is_valid():
        profile_form.save()
        messages.success(request, 'Your profile details have been updated.')
        return redirect('profile')
    if password_post and password_form.is_valid():
        user = password_form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Your password has been changed.')
        return redirect('profile')

    return render(
        request,
        'main/profile.html',
        {
            'profile_form': profile_form,
            'password_form': password_form,
        },
    )


@require_http_methods(['GET', 'POST'])
def password_reset_request(request):
    form = PasswordResetRequestForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip()
        previous_email = request.session.get('password_reset_email', '')
        if email.casefold() != previous_email.casefold():
            request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
        request.session['password_reset_email'] = email
        matching_users = get_user_model()._default_manager.filter(
            email__iexact=email,
            is_staff=True,
            is_active=True,
        )
        user = matching_users.first() if matching_users.count() == 1 else None

        if user:
            now = timezone.now()
            otp, created = PasswordResetOTP.objects.get_or_create(
                user=user,
                defaults={
                    'code_hash': '',
                    'created_at': now,
                    'expires_at': now,
                    'last_sent_at': now - OTP_RESEND_COOLDOWN,
                    'send_window_started_at': now,
                },
            )
            window_reset = now - otp.send_window_started_at >= OTP_SEND_WINDOW
            if window_reset:
                otp.send_window_started_at = now
                otp.sent_count = 0

            can_send = (
                created
                or (
                    otp.sent_count < OTP_MAX_SENDS_PER_WINDOW
                    and (
                        now - otp.last_sent_at >= OTP_RESEND_COOLDOWN
                        or (
                            _development_email_mode()
                            and not request.session.get(PASSWORD_RESET_DEV_CODE_SESSION_KEY)
                        )
                    )
                )
            )
            if window_reset and not can_send:
                otp.save(update_fields=['send_window_started_at', 'sent_count'])

            if can_send:
                code = '{:06d}'.format(secrets.randbelow(1_000_000))
                otp.code_hash = make_password(code)
                otp.created_at = now
                otp.expires_at = now + OTP_EXPIRY
                otp.last_sent_at = now
                otp.attempts = 0
                otp.sent_count += 1
                otp.save()
                try:
                    send_mail(
                        subject='Your Student Management password reset code',
                        message=(
                            'Your password reset code is {}. '
                            'It expires in 10 minutes. If you did not request this, '
                            'you can ignore this email.'
                        ).format(code),
                        from_email=None,
                        recipient_list=[user.email],
                        fail_silently=False,
                    )
                except (OSError, smtplib.SMTPException):
                    logger.exception('Could not send password reset email.')
                    request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
                    messages.error(
                        request,
                        'We could not send the email. Check the email settings in the server terminal and try again.',
                    )
                    return render(
                        request,
                        'main/password_reset.html',
                        {
                            'step': 'request',
                            'form': form,
                            'development_email_mode': _development_email_mode(),
                        },
                    )
                if _development_email_mode():
                    request.session[PASSWORD_RESET_DEV_CODE_SESSION_KEY] = code
                else:
                    request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
            elif _development_email_mode():
                messages.error(
                    request,
                    'The local code limit has been reached. Please wait before requesting another code.',
                )
        else:
            request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
            if _development_email_mode():
                messages.error(
                    request,
                    'No active staff account matches this email. Enter the exact email saved in your Profile.',
                )

        return redirect('password-reset-verify')

    return render(
        request,
        'main/password_reset.html',
        {
            'step': 'request',
            'form': form,
            'development_email_mode': _development_email_mode(),
        },
    )


@require_http_methods(['GET', 'POST'])
def password_reset_verify(request):
    email = request.session.get('password_reset_email')
    if not email:
        return redirect('password-reset-request')

    form = PasswordResetCodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        users = get_user_model()._default_manager.filter(
            email__iexact=email,
            is_staff=True,
            is_active=True,
        )
        user = users.first() if users.count() == 1 else None
        otp = PasswordResetOTP.objects.filter(user=user).first() if user else None
        now = timezone.now()

        if otp and otp.expires_at > now and otp.attempts < OTP_MAX_ATTEMPTS:
            if check_password(form.cleaned_data['code'], otp.code_hash):
                otp.delete()
                request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
                request.session.cycle_key()
                request.session[PASSWORD_RESET_SESSION_KEY] = user.pk
                request.session[PASSWORD_RESET_VERIFIED_AT_SESSION_KEY] = now.timestamp()
                return redirect('password-reset-new')

            otp.attempts += 1
            if otp.attempts >= OTP_MAX_ATTEMPTS:
                otp.delete()
                request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
            else:
                otp.save(update_fields=['attempts'])
        elif otp:
            otp.delete()
            request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)
        else:
            request.session.pop(PASSWORD_RESET_DEV_CODE_SESSION_KEY, None)

        form.add_error('code', 'That code is invalid or expired. Request a new code and try again.')

    return render(
        request,
        'main/password_reset.html',
        {
            'step': 'verify',
            'form': form,
            'development_email_mode': _development_email_mode(),
            'development_code': (
                request.session.get(PASSWORD_RESET_DEV_CODE_SESSION_KEY)
                if _development_email_mode()
                else None
            ),
            'reset_email': email,
        },
    )


@require_http_methods(['GET', 'POST'])
def password_reset_new(request):
    user_id = request.session.get(PASSWORD_RESET_SESSION_KEY)
    verified_at = request.session.get(PASSWORD_RESET_VERIFIED_AT_SESSION_KEY)
    if not user_id or not verified_at:
        return redirect('password-reset-request')

    if timezone.now().timestamp() - verified_at > OTP_EXPIRY.total_seconds():
        request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
        request.session.pop(PASSWORD_RESET_VERIFIED_AT_SESSION_KEY, None)
        return redirect('password-reset-request')

    user = get_user_model()._default_manager.filter(
        pk=user_id,
        is_staff=True,
        is_active=True,
    ).first()
    if not user:
        request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
        request.session.pop(PASSWORD_RESET_VERIFIED_AT_SESSION_KEY, None)
        return redirect('password-reset-request')

    form = SetPasswordForm(user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
        request.session.pop(PASSWORD_RESET_VERIFIED_AT_SESSION_KEY, None)
        request.session.pop('password_reset_email', None)
        messages.success(request, 'Your password has been reset. You can now sign in.')
        return redirect('admin:login')

    return render(
        request,
        'main/password_reset.html',
        {'step': 'new', 'form': form},
    )


@method_decorator(staff_member_required, name='dispatch')
class StudentListView(ListView):
    model = Student
    template_name = 'main/student_list.html'
    context_object_name = 'students'

    def get_queryset(self):
        students = Student.objects.prefetch_related('courses')
        query = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        if query:
            students = students.filter(
                models.Q(first_name__icontains=query)
                | models.Q(last_name__icontains=query)
                | models.Q(email__icontains=query)
            )
        if status in Student.Status.values:
            students = students.filter(status=status)
        return students

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_status'] = self.request.GET.get('status', '').strip()
        return context


@method_decorator(staff_member_required, name='dispatch')
class StudentCreateView(CreateView):
    model = Student
    form_class = StudentForm
    template_name = 'main/student_form.html'
    success_url = reverse_lazy('student-list')


@method_decorator(staff_member_required, name='dispatch')
class StudentUpdateView(UpdateView):
    model = Student
    form_class = StudentForm
    template_name = 'main/student_form.html'
    success_url = reverse_lazy('student-list')


@method_decorator(staff_member_required, name='dispatch')
class StudentDeleteView(DeleteView):
    model = Student
    template_name = 'main/student_confirm_delete.html'
    success_url = reverse_lazy('student-list')


@method_decorator(staff_member_required, name='dispatch')
class CourseListView(ListView):
    model = Course
    template_name = 'main/course_list.html'
    context_object_name = 'courses'

    def get_queryset(self):
        return Course.objects.prefetch_related('students')


@method_decorator(staff_member_required, name='dispatch')
class CourseCreateView(CreateView):
    model = Course
    form_class = CourseForm
    template_name = 'main/course_form.html'
    success_url = reverse_lazy('course-list')


@method_decorator(staff_member_required, name='dispatch')
class CourseUpdateView(UpdateView):
    model = Course
    form_class = CourseForm
    template_name = 'main/course_form.html'
    success_url = reverse_lazy('course-list')


@method_decorator(staff_member_required, name='dispatch')
class CourseDeleteView(DeleteView):
    model = Course
    template_name = 'main/course_confirm_delete.html'
    success_url = reverse_lazy('course-list')
