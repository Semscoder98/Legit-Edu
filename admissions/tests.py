import json
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from admissions.models import Course, Institution, InstitutionCourse
from admissions.engine import calculate_aggregate, check_course_eligibility


class AdmissionsSuiteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_admissions', verbosity=0)

    def test_seed_data_populated(self):
        self.assertGreaterEqual(Institution.objects.count(), 30)
        self.assertGreaterEqual(Course.objects.count(), 55)
        self.assertGreaterEqual(InstitutionCourse.objects.count(), 1000)
        # Verify major institutions expose rich course lists
        self.assertGreaterEqual(InstitutionCourse.objects.filter(institution__slug='unilag').count(), 40)
        self.assertGreaterEqual(InstitutionCourse.objects.filter(institution__slug='lasu').count(), 40)
        self.assertGreaterEqual(InstitutionCourse.objects.filter(institution__slug='oau').count(), 40)

    def test_all_admissions_pages_render(self):
        urls = [
            reverse('admissions_hub'),
            reverse('aggregate_calculator'),
            reverse('institution_calculator', kwargs={'institution_slug': 'lasu'}),
            reverse('institution_calculator', kwargs={'institution_slug': 'unilag'}),
            reverse('eligibility_checker'),
            reverse('course_detail', kwargs={'course_slug': 'computer-science'}),
            reverse('course_advisor'),
            reverse('grading_systems'),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f'Failed loading {url}')

    def test_unilag_50_30_20_calculation_and_one_sitting_rule(self):
        unilag = Institution.objects.get(slug='unilag')
        offering = InstitutionCourse.objects.get(institution=unilag, course__slug='computer-science')

        # 320 / 8 = 40.0 + 24.0 + (5 * 4.0 = 20.0) = 84.0
        res = calculate_aggregate(
            institution=unilag,
            jamb_score=320,
            putme_score=24,
            olevel_grades=['A1', 'A1', 'A1', 'A1', 'A1'],
            sittings=1,
            offering=offering,
        )
        self.assertAlmostEqual(res['total_aggregate'], 84.0, places=2)
        self.assertEqual(res['verdict']['code'], 'strong_merit')
        self.assertEqual(res['warnings'], [])

        # Two sittings must trigger warning & ineligible verdict at UNILAG
        res_two = calculate_aggregate(
            institution=unilag,
            jamb_score=320,
            putme_score=24,
            olevel_grades=['A1', 'A1', 'A1', 'A1', 'A1'],
            sittings=2,
            offering=offering,
        )
        self.assertEqual(res_two['verdict']['code'], 'ineligible')
        self.assertTrue(len(res_two['warnings']) >= 1)

    def test_lasu_online_screening_and_two_sitting_adjustment(self):
        lasu = Institution.objects.get(slug='lasu')
        offering = InstitutionCourse.objects.get(institution=lasu, course__slug='computer-science')

        # 280 / 8 = 35.0 + (5 * 9.0 = 45.0) = 80.0
        res1 = calculate_aggregate(
            institution=lasu,
            jamb_score=280,
            olevel_grades=['B2', 'B2', 'B2', 'B2', 'B2'],
            sittings=1,
            offering=offering,
        )
        self.assertAlmostEqual(res1['total_aggregate'], 80.0, places=2)
        self.assertEqual(res1['verdict']['code'], 'strong_merit')

        # Two sittings applies -1.5 deduction
        res2 = calculate_aggregate(
            institution=lasu,
            jamb_score=280,
            olevel_grades=['B2', 'B2', 'B2', 'B2', 'B2'],
            sittings=2,
            offering=offering,
        )
        self.assertAlmostEqual(res2['total_aggregate'], 78.5, places=2)

    def test_ui_50_50_calculation_ignores_olevel_points(self):
        ui = Institution.objects.get(slug='ui')
        offering = InstitutionCourse.objects.get(institution=ui, course__slug='computer-science')
        res = calculate_aggregate(
            institution=ui,
            jamb_score=300,
            putme_score=70,
            olevel_grades=['C6', 'C6', 'C6', 'C6', 'C6'],
            sittings=1,
            offering=offering,
        )
        # 300/8 = 37.5 + 70/2 = 35.0 -> 72.5
        self.assertAlmostEqual(res['total_aggregate'], 72.5, places=2)
        self.assertEqual(res['components']['olevel_points'], 0.0)

    def test_api_calculate_and_offerings_endpoints(self):
        off_resp = self.client.get(reverse('api_institution_offerings', kwargs={'slug': 'lasu'}))
        self.assertEqual(off_resp.status_code, 200)
        off_data = off_resp.json()
        self.assertEqual(off_data['institution']['short_name'], 'LASU')
        self.assertTrue(len(off_data['offerings']) > 10)

        calc_resp = self.client.post(
            reverse('api_calculate_aggregate'),
            data=json.dumps({
                'institution_slug': 'unilag',
                'course_slug': 'law',
                'jamb_score': 288,
                'putme_score': 22,
                'sittings': 1,
                'olevel_grades': [
                    {'subject': 'English Language', 'grade': 'A1'},
                    {'subject': 'Mathematics', 'grade': 'B2'},
                    {'subject': 'Literature in English', 'grade': 'A1'},
                    {'subject': 'Government', 'grade': 'B3'},
                    {'subject': 'CRS / IRS', 'grade': 'B2'},
                ],
            }),
            content_type='application/json',
        )
        self.assertEqual(calc_resp.status_code, 200)
        calc_data = calc_resp.json()
        # 288/8=36 + 22 + (4 + 3.6 + 4 + 3.2 + 3.6 = 18.4) = 76.4
        self.assertAlmostEqual(calc_data['total_aggregate'], 76.4, places=2)
        self.assertEqual(calc_data['verdict']['code'], 'strong_merit')

    def test_ibass_eligibility_checker_api(self):
        # Qualifying Medicine candidate
        resp_ok = self.client.post(
            reverse('api_check_eligibility'),
            data=json.dumps({
                'course_slug': 'medicine-and-surgery',
                'institution_slug': 'unilag',
                'entry_mode': 'utme',
                'jamb_score': 290,
                'sittings': 1,
                'utme_subjects': ['English Language', 'Biology', 'Chemistry', 'Physics'],
                'olevel_results': [
                    {'subject': 'English Language', 'grade': 'B2'},
                    {'subject': 'Mathematics', 'grade': 'B2'},
                    {'subject': 'Biology', 'grade': 'A1'},
                    {'subject': 'Chemistry', 'grade': 'B2'},
                    {'subject': 'Physics', 'grade': 'B3'},
                ],
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(resp_ok.json()['overall']['status'], 'eligible')

        # Disqualified Medicine candidate (missing Physics + D7 in Biology)
        resp_fail = self.client.post(
            reverse('api_check_eligibility'),
            data=json.dumps({
                'course_slug': 'medicine-and-surgery',
                'institution_slug': 'unilag',
                'entry_mode': 'utme',
                'jamb_score': 290,
                'sittings': 2,
                'utme_subjects': ['English Language', 'Biology', 'Chemistry', 'Economics'],
                'olevel_results': [
                    {'subject': 'English Language', 'grade': 'B2'},
                    {'subject': 'Mathematics', 'grade': 'B2'},
                    {'subject': 'Biology', 'grade': 'D7'},
                    {'subject': 'Chemistry', 'grade': 'B2'},
                    {'subject': 'Physics', 'grade': 'B3'},
                ],
            }),
            content_type='application/json',
        )
        self.assertEqual(resp_fail.status_code, 200)
        self.assertEqual(resp_fail.json()['overall']['status'], 'ineligible')

    def test_course_advisor_api(self):
        resp = self.client.post(
            reverse('api_advise_courses'),
            data=json.dumps({
                'jamb_score': 255,
                'sittings': 1,
                'utme_subjects': ['English Language', 'Mathematics', 'Physics', 'Chemistry'],
                'olevel_subjects': ['English Language', 'Mathematics', 'Physics', 'Chemistry', 'Biology', 'Further Mathematics'],
                'interests': ['technology', 'engineering'],
                'institution_type': 'all',
            }),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        qualified_slugs = [c['slug'] for c in data['qualified']]
        self.assertIn('computer-science', qualified_slugs)
        self.assertIn('electrical-and-electronics-engineering', qualified_slugs)

    def test_admin_institution_form_updates_formula_without_json(self):
        from admissions.admin import InstitutionAdminForm
        lasu = Institution.objects.get(slug='lasu')
        form_data = {
            'name': lasu.name,
            'short_name': lasu.short_name,
            'slug': lasu.slug,
            'institution_type': lasu.institution_type,
            'state': lasu.state,
            'city': lasu.city,
            'website_url': lasu.website_url,
            'portal_url': lasu.portal_url,
            'grading_scale': lasu.grading_scale,
            'jamb_cutoff_general': 200,
            'screening_mode': 'jamb_olevel',
            'jamb_weight': 60.0,
            'putme_weight': 0.0,
            'putme_max_raw': 0.0,
            'olevel_weight': 40.0,
            'olevel_subjects_counted': 5,
            'accepts_two_sittings': True,
            'one_sitting_bonus': 0.0,
            'two_sitting_penalty': 1.0,
            'two_sitting_policy': lasu.two_sitting_policy,
            'formula_summary': '(JAMB x 0.15) [60%] + Best 5 O-Level [40%] = 100%',
            'formula_notes': 'Updated Senate formula.',
            'grade_a1': 8.0,
            'grade_b2': 7.0,
            'grade_b3': 6.0,
            'grade_c4': 5.0,
            'grade_c5': 4.0,
            'grade_c6': 3.0,
            'grade_d7': 0.0,
            'grade_e8': 0.0,
            'grade_f9': 0.0,
            'is_featured': True,
            'is_active': True,
            'order': 1,
        }
        form = InstitutionAdminForm(data=form_data, instance=lasu)
        self.assertTrue(form.is_valid(), form.errors)
        updated = form.save()
        self.assertEqual(updated.jamb_weight, 60.0)
        self.assertEqual(updated.olevel_scale['A1'], 8.0)
        self.assertEqual(updated.olevel_scale['C6'], 3.0)

        # Weights not totaling 100% must fail cleanly
        bad_data = dict(form_data, jamb_weight=70.0, olevel_weight=40.0)
        bad_form = InstitutionAdminForm(data=bad_data, instance=lasu)
        self.assertFalse(bad_form.is_valid())

    def test_admin_pages_render_for_staff(self):
        from django.contrib.auth.models import User
        admin_user = User.objects.create_superuser('admtest', 'adm@test.com', 'pass12345')
        self.client.force_login(admin_user)
        lasu = Institution.objects.get(slug='lasu')
        course = Course.objects.get(slug='computer-science')
        for url in [
            '/admin/admissions/institution/',
            f'/admin/admissions/institution/{lasu.id}/change/',
            '/admin/admissions/institution/add/',
            '/admin/admissions/course/',
            f'/admin/admissions/course/{course.id}/change/',
            '/admin/admissions/institutioncourse/',
            '/admin/admissions/faculty/',
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Admin page failed: {url}')
