import io
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from classroom.models import ExamAttempt, ExamType, Subject


class StudentAccountAndCBTGateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_classroom', stdout=io.StringIO())
        cls.student_a = User.objects.create_user(
            username='amina_utme',
            email='amina@example.com',
            password='StrongPassword123!',
            first_name='Amina',
            last_name='Adeyemi',
        )
        cls.student_b = User.objects.create_user(
            username='tunde_utme',
            email='tunde@example.com',
            password='StrongPassword123!',
            first_name='Tunde',
            last_name='Bello',
        )

    def test_student_registration_creates_profile_and_honors_next_redirect(self):
        jamb_url = reverse('jamb_exam_setup')
        resp = self.client.post(
            f"{reverse('register')}?next={jamb_url}",
            {
                'first_name': 'Zainab',
                'last_name': 'Ogunleye',
                'username': 'zainab_2026',
                'email': 'zainab@example.com',
                'target_exam': 'jamb',
                'target_institution': 'UNILAG',
                'intended_course': 'Computer Science',
                'password1': 'SecurePass2026!',
                'password2': 'SecurePass2026!',
                'next': jamb_url,
            },
        )
        self.assertRedirects(resp, jamb_url)
        user = User.objects.get(username='zainab_2026')
        self.assertEqual(user.first_name, 'Zainab')
        self.assertEqual(user.email, 'zainab@example.com')
        self.assertEqual(user.profile.target_institution, 'UNILAG')
        self.assertEqual(user.profile.intended_course, 'Computer Science')

    def test_login_supports_username_and_email_and_post_logout(self):
        # Login via email address
        resp = self.client.post(reverse('login'), {
            'identifier': 'amina@example.com',
            'password': 'StrongPassword123!',
            'remember_me': 'on',
        })
        self.assertRedirects(resp, reverse('student_dashboard'))

        # Dashboard loads cleanly
        dash = self.client.get(reverse('student_dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'Amina Adeyemi')

        # POST logout works cleanly
        out = self.client.post(reverse('logout'))
        self.assertRedirects(out, reverse('home'))

        # Login via username with next param
        cbt_url = reverse('cbt_exam_setup')
        resp2 = self.client.post(reverse('login'), {
            'identifier': 'amina_utme',
            'password': 'StrongPassword123!',
            'next': cbt_url,
        })
        self.assertRedirects(resp2, cbt_url)

    def test_cbt_attempts_are_isolated_per_student_account(self):
        jamb = ExamType.objects.get(slug='jamb')
        eng = Subject.objects.get(slug='english-language')

        # Guest cannot start CBT or save answers
        guest_start = self.client.post(reverse('start_cbt_session'), {
            'exam_type': 'jamb',
            'subjects': [eng.id],
        })
        self.assertEqual(guest_start.status_code, 302)
        self.assertIn('/accounts/login/', guest_start['Location'])

        # Student A starts a session
        self.client.force_login(self.student_a)
        start_resp = self.client.post(reverse('start_cbt_session'), {
            'exam_type': 'jamb',
            'mode': 'practice',
            'subjects': [eng.id],
            'questions_per_subject': 2,
            'include_related_exams': 'on',
        })
        self.assertEqual(start_resp.status_code, 302)
        attempt = ExamAttempt.objects.latest('id')
        self.assertEqual(attempt.user_id, self.student_a.id)

        # Unauthenticated AJAX save returns 401
        self.client.logout()
        anon_save = self.client.post(
            reverse('save_cbt_answer', args=[attempt.session_uuid]),
            data='{}',
            content_type='application/json',
        )
        self.assertEqual(anon_save.status_code, 401)

        # Student B cannot open Student A's live CBT session
        self.client.force_login(self.student_b)
        b_resp = self.client.get(reverse('cbt_session', args=[attempt.session_uuid]))
        self.assertEqual(b_resp.status_code, 302)
        self.assertEqual(b_resp['Location'], reverse('classroom_hub'))
