import json
import re

from django.core import mail
from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from .models import Course, PasswordResetOTP, Student


class StudentManagementTests(TestCase):
    def setUp(self):
        self.admin_user = get_user_model().objects.create_superuser(
            username='school-admin',
            email='admin@example.com',
            password='Secure-test-password-2026',
        )
        self.client.force_login(self.admin_user)
        self.math = Course.objects.create(name='Mathematics', code='MATH')
        self.science = Course.objects.create(name='Science', code='SCI')

    def test_dashboard_shows_student_and_course_counts(self):
        Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
            status=Student.Status.ACTIVE,
        )
        Student.objects.create(
            first_name='Noah',
            last_name='Singh',
            email='noah@example.com',
            status=Student.Status.INACTIVE,
        )

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_students'], 2)
        self.assertEqual(response.context['active_students'], 1)
        self.assertEqual(response.context['inactive_students'], 1)
        self.assertEqual(response.context['total_courses'], 2)
        self.assertContains(response, 'Ask School Assistant')

    def test_school_assistant_lists_active_learners_from_database(self):
        Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
            status=Student.Status.ACTIVE,
        )
        Student.objects.create(
            first_name='Noah',
            last_name='Singh',
            email='noah@example.com',
            status=Student.Status.INACTIVE,
        )

        response = self.client.post(
            reverse('school-assistant'),
            data=json.dumps({'message': 'Find active leaners'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()['answer'],
            'Active learners (1):\n- Asha Kumar',
        )

    def test_school_assistant_counts_live_records_and_course_enrollment(self):
        student = Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
            status=Student.Status.ACTIVE,
        )
        student.courses.add(self.math)

        response = self.client.post(
            reverse('school-assistant'),
            data=json.dumps({'message': 'How many active learners?'}),
            content_type='application/json',
        )
        self.assertEqual(response.json()['answer'], 'There is 1 active learner in the database.')

        response = self.client.post(
            reverse('school-assistant'),
            data=json.dumps({'message': 'How many learners are in Mathematics?'}),
            content_type='application/json',
        )
        self.assertEqual(response.json()['answer'], 'There is 1 learner enrolled in Mathematics.')

    def test_admin_home_renders_animated_workspace_and_actions(self):
        response = self.client.get(reverse('admin:index'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your workspace')
        self.assertContains(response, 'Students')
        self.assertContains(response, 'Courses')
        self.assertContains(response, 'Recent actions')
        self.assertContains(response, 'admin_dashboard.css')
        self.assertContains(response, 'Ask School Assistant')
        self.assertContains(response, 'Profile')
        self.assertNotContains(response, 'Change password')

    def test_student_can_be_enrolled_in_multiple_courses(self):
        response = self.client.post(
            reverse('student-add'),
            {
                'first_name': 'Asha',
                'last_name': 'Kumar',
                'email': 'asha@example.com',
                'phone': '5550100',
                'courses': [str(self.math.pk), str(self.science.pk)],
                'status': Student.Status.ACTIVE,
            },
        )

        self.assertRedirects(response, reverse('student-list'))
        student = Student.objects.get(email='asha@example.com')
        self.assertSetEqual(
            set(student.courses.values_list('pk', flat=True)),
            {self.math.pk, self.science.pk},
        )

    def test_student_search_and_status_filter(self):
        Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
            status=Student.Status.ACTIVE,
        )
        Student.objects.create(
            first_name='Noah',
            last_name='Singh',
            email='noah@example.com',
            status=Student.Status.INACTIVE,
        )

        response = self.client.get(
            reverse('student-list'),
            {'q': 'asha', 'status': Student.Status.ACTIVE},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Asha Kumar')
        self.assertNotContains(response, 'Noah Singh')

    def test_student_delete_only_removes_on_post(self):
        student = Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
        )
        url = reverse('student-delete', args=[student.pk])

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Student.objects.filter(pk=student.pk).exists())

        response = self.client.post(url)
        self.assertRedirects(response, reverse('student-list'))
        self.assertFalse(Student.objects.filter(pk=student.pk).exists())

    def test_student_update_changes_the_saved_record(self):
        student = Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
        )

        response = self.client.post(
            reverse('student-edit', args=[student.pk]),
            {
                'first_name': 'Asha',
                'last_name': 'Kumar',
                'email': 'asha.kumar@example.com',
                'phone': '5550100',
                'courses': [str(self.math.pk)],
                'status': Student.Status.INACTIVE,
            },
        )

        self.assertRedirects(response, reverse('student-list'))
        student.refresh_from_db()
        self.assertEqual(student.email, 'asha.kumar@example.com')
        self.assertEqual(student.status, Student.Status.INACTIVE)

    def test_course_pages_create_and_list_courses(self):
        response = self.client.post(
            reverse('course-add'),
            {
                'name': 'History',
                'code': 'HIST',
                'description': 'World history',
            },
        )

        self.assertRedirects(response, reverse('course-list'))
        self.assertTrue(Course.objects.filter(name='History').exists())

        response = self.client.get(reverse('course-list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'History')

    def test_course_delete_keeps_students_and_removes_enrollment(self):
        student = Student.objects.create(
            first_name='Asha',
            last_name='Kumar',
            email='asha@example.com',
        )
        student.courses.add(self.math)

        response = self.client.post(reverse('course-delete', args=[self.math.pk]))

        self.assertRedirects(response, reverse('course-list'))
        self.assertTrue(Student.objects.filter(pk=student.pk).exists())
        self.assertFalse(Course.objects.filter(pk=self.math.pk).exists())
        student.refresh_from_db()
        self.assertEqual(student.courses.count(), 0)

    def test_management_pages_require_staff_login(self):
        self.client.logout()

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])

    def test_branded_admin_login_authenticates_staff(self):
        self.client.logout()
        login_url = reverse('admin:login')

        response = self.client.get(login_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Make room for')
        self.assertContains(response, 'Sign in to dashboard')
        self.assertContains(response, 'Forgot your password?')

        response = self.client.post(
            login_url,
            {
                'username': 'school-admin',
                'password': 'Secure-test-password-2026',
                'next': reverse('dashboard'),
            },
        )

        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_branded_admin_logout_page_confirms_session_is_closed(self):
        response = self.client.post(reverse('admin:logout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'You are signed out.')
        self.assertContains(response, 'Your school records are still saved')
        self.assertContains(response, 'Sign in again')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_profile_updates_username_and_recovery_email(self):
        response = self.client.get(reverse('profile'))

        self.assertContains(response, 'Forgot your password? Recover it by email')

        response = self.client.post(
            reverse('profile'),
            {
                'profile-username': 'school-admin-new',
                'profile-email': 'admin-new@example.com',
                'save_profile': '',
            },
        )

        self.assertRedirects(response, reverse('profile'))
        self.admin_user.refresh_from_db()
        self.assertEqual(self.admin_user.username, 'school-admin-new')
        self.assertEqual(self.admin_user.email, 'admin-new@example.com')

    def test_profile_password_change_keeps_staff_session(self):
        response = self.client.post(
            reverse('profile'),
            {
                'password-old_password': 'Secure-test-password-2026',
                'password-new_password1': 'Another-Strong-Password-2026!',
                'password-new_password2': 'Another-Strong-Password-2026!',
                'change_password': '',
            },
        )

        self.assertRedirects(response, reverse('profile'))
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.check_password('Another-Strong-Password-2026!'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_email_otp_resets_staff_password(self):
        self.client.logout()
        response = self.client.post(
            reverse('password-reset-request'),
            {'email': self.admin_user.email},
        )

        self.assertRedirects(response, reverse('password-reset-verify'))
        self.assertEqual(len(mail.outbox), 1)
        code = re.search(r'code is (\d{6})', mail.outbox[0].body).group(1)
        otp = PasswordResetOTP.objects.get(user=self.admin_user)

        wrong_code = '000000' if code != '000000' else '000001'
        response = self.client.post(
            reverse('password-reset-verify'),
            {'code': wrong_code},
        )
        self.assertEqual(response.status_code, 200)
        otp.refresh_from_db()
        self.assertEqual(otp.attempts, 1)

        response = self.client.post(
            reverse('password-reset-verify'),
            {'code': code},
        )
        self.assertRedirects(response, reverse('password-reset-new'))

        response = self.client.post(
            reverse('password-reset-new'),
            {
                'new_password1': 'Another-Strong-Password-2026!',
                'new_password2': 'Another-Strong-Password-2026!',
            },
        )

        self.assertRedirects(response, reverse('admin:login'))
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.check_password('Another-Strong-Password-2026!'))
        self.assertFalse(PasswordResetOTP.objects.filter(user=self.admin_user).exists())

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend',
        DEBUG=True,
    )
    def test_local_email_backend_shows_code_in_reset_screen(self):
        self.client.logout()
        response = self.client.post(
            reverse('password-reset-request'),
            {'email': self.admin_user.email},
        )

        self.assertRedirects(response, reverse('password-reset-verify'))
        code = self.client.session.get('password_reset_dev_code')
        self.assertRegex(code, r'^\d{6}$')

        response = self.client.get(reverse('password-reset-verify'))

        self.assertContains(response, 'Use the local code shown below')
        self.assertContains(response, 'Local development code')
        self.assertContains(response, code)

        response = self.client.post(
            reverse('password-reset-verify'),
            {'code': code},
        )
        self.assertRedirects(response, reverse('password-reset-new'))

        response = self.client.post(
            reverse('password-reset-new'),
            {
                'new_password1': 'Another-Strong-Password-2026!',
                'new_password2': 'Another-Strong-Password-2026!',
            },
        )

        self.assertRedirects(response, reverse('admin:login'))
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.check_password('Another-Strong-Password-2026!'))

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend',
        DEBUG=True,
    )
    def test_verify_screen_can_generate_a_fresh_local_code(self):
        self.client.logout()
        self.client.post(
            reverse('password-reset-request'),
            {'email': self.admin_user.email},
        )
        session = self.client.session
        session.pop('password_reset_dev_code')
        session.save()

        response = self.client.get(reverse('password-reset-verify'))

        self.assertContains(response, 'Generate a fresh local code')
        self.assertContains(response, 'No code is saved in this browser session')

        response = self.client.post(
            reverse('password-reset-request'),
            {'email': self.admin_user.email},
        )

        self.assertRedirects(response, reverse('password-reset-verify'))
        code = self.client.session.get('password_reset_dev_code')
        self.assertRegex(code, r'^\d{6}$')
        response = self.client.get(reverse('password-reset-verify'))
        self.assertContains(response, 'Local development code')
        self.assertContains(response, code)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend',
        DEBUG=True,
    )
    def test_local_reset_explains_when_email_does_not_match_staff_account(self):
        self.client.logout()

        response = self.client.post(
            reverse('password-reset-request'),
            {'email': 'different@example.com'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('password-reset-verify'))
        self.assertFalse(PasswordResetOTP.objects.exists())
        response = self.client.get(reverse('password-reset-verify'))
        self.assertContains(response, 'No active staff account matches this email')
