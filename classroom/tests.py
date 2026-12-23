import base64
import io
import json
import tempfile
import zipfile
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from classroom.importers import (
    commit_questions,
    generate_csv_template_string,
    generate_json_template_string,
    generate_zip_template_bytes,
    parse_csv_file,
    parse_json_file,
    parse_past_question_text,
)
from classroom.models import ExamAttempt, ExamType, Question, Subject


class ClassroomEndToEndTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_classroom', stdout=io.StringIO())
        cls.staff_user = User.objects.create_user(
            username='staffeditor',
            password='Password123!',
            is_staff=True,
            is_superuser=True,
        )
        cls.student_user = User.objects.create_user(
            username='student1',
            password='Password123!',
        )

    def test_public_classroom_pages_load_without_upload_links(self):
        public_urls = [
            reverse('home'),
            reverse('classroom_hub'),
            reverse('question_bank'),
        ]
        protected_cbt_urls = [
            reverse('jamb_exam_setup'),
            reverse('cbt_exam_setup'),
            reverse('exam_type_setup', args=['waec']),
            reverse('exam_type_setup', args=['neco']),
            reverse('exam_type_setup', args=['post-utme']),
            reverse('classroom_analytics'),
        ]
        upload_url = reverse('question_upload_portal')
        self.assertTrue(upload_url.startswith('/admin/'))

        # Public pages load for guests without admin upload links
        for url in public_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Failed loading {url}')
            self.assertNotContains(resp, upload_url)
            self.assertNotContains(resp, 'Upload Questions')

        # CBT & personal analytics pages redirect guests to student login with ?next=
        for url in protected_cbt_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f'Expected login redirect for {url}')
            self.assertIn('/accounts/login/', resp['Location'])

        # Logged-in students can access all CBT setup & analytics pages cleanly
        self.client.force_login(self.student_user)
        for url in protected_cbt_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Failed loading {url} for logged-in student')
            self.assertNotContains(resp, upload_url)
            self.assertNotContains(resp, 'Upload Questions')

        # Old public upload route no longer exists
        self.assertEqual(self.client.get('/classroom/upload/').status_code, 404)

    def test_upload_portal_restricted_to_admins(self):
        upload_url = reverse('question_upload_portal')
        csv_url = reverse('download_csv_template')
        json_url = reverse('download_json_template')
        parse_url = reverse('parse_pdf_upload')
        commit_url = reverse('commit_parsed_questions')

        # Anonymous users are redirected to admin login / forbidden
        for protected_url in (upload_url, csv_url, json_url):
            resp = self.client.get(protected_url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn('/admin/login/', resp['Location'])
        self.assertEqual(self.client.post(parse_url, {'raw_text': 'test'}).status_code, 403)
        self.assertEqual(self.client.post(commit_url, data='{}', content_type='application/json').status_code, 403)

        # Logged-in regular (non-staff) users are also redirected / forbidden
        self.client.force_login(self.student_user)
        for protected_url in (upload_url, csv_url, json_url):
            resp = self.client.get(protected_url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn('/admin/login/', resp['Location'])
        self.assertEqual(self.client.post(parse_url, {'raw_text': 'test'}).status_code, 403)
        self.assertEqual(self.client.post(commit_url, data='{}', content_type='application/json').status_code, 403)

        # Staff / Admin users can access upload portal and see links in Django Admin
        self.client.force_login(self.staff_user)
        portal_resp = self.client.get(upload_url)
        self.assertEqual(portal_resp.status_code, 200)
        self.assertContains(portal_resp, 'Upload PDFs, Templates &amp; Sync Internet Past Questions')

        admin_index_resp = self.client.get(reverse('admin:index'))
        self.assertEqual(admin_index_resp.status_code, 200)
        self.assertContains(admin_index_resp, upload_url)

        q_changelist_resp = self.client.get(reverse('admin:classroom_question_changelist'))
        self.assertEqual(q_changelist_resp.status_code, 200)
        self.assertContains(q_changelist_resp, upload_url)

    def test_downloadable_templates_roundtrip(self):
        self.client.force_login(self.staff_user)
        csv_resp = self.client.get(reverse('download_csv_template'))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])
        csv_rows = parse_csv_file(io.BytesIO(csv_resp.content))
        self.assertGreaterEqual(len(csv_rows), 2)

        json_resp = self.client.get(reverse('download_json_template'))
        self.assertEqual(json_resp.status_code, 200)
        json_rows = parse_json_file(io.BytesIO(json_resp.content))
        self.assertGreaterEqual(len(json_rows), 2)

    def test_pdf_text_parser_inline_and_answer_key(self):
        sample_pdf_text = """
        1. What is the chemical symbol for Sodium?
        A. So
        B. Na
        C. Sd
        D. S

        2. Who was the first Prime Minister of Nigeria?
        A. Nnamdi Azikiwe
        B. Obafemi Awolowo
        C. Abubakar Tafawa Balewa
        D. Ahmadu Bello

        ANSWER KEY
        1. B
        2. C
        """
        parsed = parse_past_question_text(sample_pdf_text)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]['correct_option'], 'B')
        self.assertTrue(parsed[0]['has_answer'])
        self.assertEqual(parsed[1]['correct_option'], 'C')
        self.assertEqual(parsed[1]['option_c'], 'Abubakar Tafawa Balewa')

        jamb = ExamType.objects.get(slug='jamb')
        chem = Subject.objects.get(slug='chemistry')
        _, summary1 = commit_questions(parsed, source_type='pdf', source_name='test.pdf', default_exam=jamb, default_subject=chem, default_year=2023)
        self.assertEqual(summary1['imported'], 2)
        self.assertEqual(summary1['skipped_duplicates'], 0)

        # Re-importing the exact same PDF skips duplicates cleanly
        _, summary2 = commit_questions(parsed, source_type='pdf', source_name='test.pdf', default_exam=jamb, default_subject=chem, default_year=2023)
        self.assertEqual(summary2['imported'], 0)
        self.assertEqual(summary2['skipped_duplicates'], 2)

    def test_full_jamb_cbt_session_lifecycle(self):
        self.client.force_login(self.student_user)
        eng = Subject.objects.get(slug='english-language')
        mth = Subject.objects.get(slug='mathematics')
        phy = Subject.objects.get(slug='physics')
        chm = Subject.objects.get(slug='chemistry')

        start_resp = self.client.post(reverse('start_cbt_session'), {
            'exam_type': 'jamb',
            'mode': 'exam',
            'compulsory_subject_id': eng.id,
            'subjects': [eng.id, mth.id, phy.id, chm.id],
            'questions_per_subject': 3,
            'duration_minutes': 60,
            'candidate_name': 'Chidi Okafor',
            'include_related_exams': 'on',
        })
        self.assertEqual(start_resp.status_code, 302)

        attempt = ExamAttempt.objects.latest('id')
        self.assertEqual(attempt.user_id, self.student_user.id)
        self.assertEqual(attempt.total_questions, 12)
        self.assertEqual(attempt.subjects.count(), 4)

        # Open live session page
        session_resp = self.client.get(reverse('cbt_session', args=[attempt.session_uuid]))
        self.assertEqual(session_resp.status_code, 200)
        self.assertContains(session_resp, 'Chidi Okafor')

        # Answer first 6 correctly, next 3 wrong, leave 3 unanswered
        answers = list(attempt.answers.select_related('question').order_by('order'))
        for idx, ans in enumerate(answers[:6]):
            ajax_resp = self.client.post(
                reverse('save_cbt_answer', args=[attempt.session_uuid]),
                data=json.dumps({
                    'answer_id': ans.id,
                    'selected_option': ans.question.correct_option,
                    'is_flagged': idx == 0,
                    'time_spent_seconds': 45,
                }),
                content_type='application/json',
            )
            self.assertEqual(ajax_resp.status_code, 200)
            self.assertTrue(ajax_resp.json()['ok'])

        for ans in answers[6:9]:
            wrong_opt = 'A' if ans.question.correct_option != 'A' else 'B'
            self.client.post(
                reverse('save_cbt_answer', args=[attempt.session_uuid]),
                data=json.dumps({'answer_id': ans.id, 'selected_option': wrong_opt}),
                content_type='application/json',
            )

        # Submit exam
        submit_resp = self.client.post(reverse('submit_cbt_session', args=[attempt.session_uuid]), {
            'time_spent_seconds': 180,
        })
        self.assertEqual(submit_resp.status_code, 302)

        attempt.refresh_from_db()
        self.assertTrue(attempt.is_completed)
        self.assertEqual(attempt.correct_count, 6)
        self.assertEqual(attempt.wrong_count, 3)
        self.assertEqual(attempt.unanswered_count, 3)
        self.assertEqual(attempt.score_percentage, 50.0)
        self.assertEqual(attempt.scaled_score, 200)  # 50% of 400

        # Check result slip page
        res_resp = self.client.get(reverse('cbt_result', args=[attempt.session_uuid]))
        self.assertEqual(res_resp.status_code, 200)
        self.assertContains(res_resp, '200')

        # Test retake missed questions
        retake_resp = self.client.post(reverse('retake_missed_questions', args=[attempt.session_uuid]))
        self.assertEqual(retake_resp.status_code, 302)
        retake_attempt = ExamAttempt.objects.latest('id')
        self.assertEqual(retake_attempt.mode, 'practice')
        self.assertEqual(retake_attempt.total_questions, 6)  # 3 wrong + 3 unanswered

    def test_staff_upload_and_parse_endpoints(self):
        self.client.force_login(self.staff_user)

        # Test PDF/text parse endpoint
        parse_resp = self.client.post(reverse('parse_pdf_upload'), {
            'source_name': 'JAMB_Bio_2023.pdf',
            'raw_text': '1. The basic unit of life is the ____.\nA. Tissue\nB. Organ\nC. Cell\nD. System\nAnswer: C\nExplanation: All living organisms are made of cells.',
        })
        self.assertEqual(parse_resp.status_code, 200)
        data = parse_resp.json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['parsed_count'], 1)

        # Commit parsed question
        jamb = ExamType.objects.get(slug='jamb')
        bio = Subject.objects.get(slug='biology')
        commit_resp = self.client.post(
            reverse('commit_parsed_questions'),
            data=json.dumps({
                'exam_type_id': jamb.id,
                'subject_id': bio.id,
                'year': 2023,
                'source_name': 'JAMB_Bio_2023.pdf',
                'source_type': 'pdf',
                'questions': data['questions'],
            }),
            content_type='application/json',
        )
        self.assertEqual(commit_resp.status_code, 200)
        self.assertEqual(commit_resp.json()['imported'], 1)

        # Test CSV file upload through portal with blank default_subject ("From CSV") and blank default_year
        csv_bytes = generate_csv_template_string().encode('utf-8')
        upload_file = SimpleUploadedFile('sample.csv', csv_bytes, content_type='text/csv')
        resp = self.client.post(reverse('question_upload_portal'), {
            'action': 'upload_csv',
            'data_file': upload_file,
            'default_exam': jamb.id,
            'default_subject': '',
            'default_year': '',
        })
        self.assertEqual(resp.status_code, 302)

        # Test CSV upload matching JAMB Government CSV format with quoted commas and blank explanation
        gov_csv = (
            'exam_type,subject,year,topic,section,passage,question_text,option_a,option_b,option_c,option_d,option_e,correct_option,explanation,difficulty,source_reference\n'
            'jamb,Government,2010,Basic Concepts in Government,,,Nation-state is synonymous with,self-actualization,sovereignty,liberation,nationalism,,B,,medium,JAMB UTME 2010 Past Question\n'
            'jamb,Government,2010,Electoral Process & Franchise,,,"In a parliamentary system, when the legislature passes a vote of no confidence on the executive, it means that the",executive is expected to go on suspension,legislature ceases to trust the executive,executive is required to resign,legislature commences legal proceeding against the executive,,C,,medium,JAMB UTME 2010 Past Question\n'
        ).encode('utf-8')
        gov_file = SimpleUploadedFile('jamb_government.csv', gov_csv, content_type='text/csv')
        before_count = Question.objects.count()
        gov_resp = self.client.post(reverse('question_upload_portal'), {
            'action': 'upload_csv',
            'data_file': gov_file,
            'default_exam': '',
            'default_subject': '',
            'default_year': '',
        })
        self.assertEqual(gov_resp.status_code, 302)
        self.assertEqual(Question.objects.count(), before_count + 2)

    def test_zip_and_multi_image_diagram_uploads_and_rendering(self):
        png_bytes = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
        )
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                # Non-staff cannot download ZIP template
                self.assertEqual(self.client.get(reverse('download_zip_template')).status_code, 302)

                self.client.force_login(self.staff_user)

                # Staff can download ZIP template
                zip_tpl_resp = self.client.get(reverse('download_zip_template'))
                self.assertEqual(zip_tpl_resp.status_code, 200)
                self.assertIn('application/zip', zip_tpl_resp['Content-Type'])
                with zipfile.ZipFile(io.BytesIO(zip_tpl_resp.content)) as zf:
                    names = zf.namelist()
                    self.assertIn('questions.csv', names)
                    self.assertIn('images/sample_circuit.png', names)

                # Build a ZIP bundle with question diagram + image-only options A-D + explanation diagram
                csv_content = (
                    'exam_type,subject,year,topic,section,passage,question_text,'
                    'option_a,option_b,option_c,option_d,option_e,correct_option,explanation,difficulty,source_reference,'
                    'question_image,option_a_image,option_b_image,option_c_image,option_d_image,option_e_image,explanation_image\n'
                    'jamb,Physics,2023,Motion,,,"Which velocity-time graph represents uniform acceleration?",'
                    ',,,,,B,"Constant positive slope means uniform acceleration.",medium,JAMB 2023,'
                    'stem_diagram.png,graph_a.png,graph_b.png,graph_c.png,graph_d.png,,exp_graph.png\n'
                )
                zip_buf = io.BytesIO()
                with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr('questions.csv', csv_content)
                    for fname in ('stem_diagram.png', 'graph_a.png', 'graph_b.png', 'graph_c.png', 'graph_d.png', 'exp_graph.png'):
                        zf.writestr(f'images/{fname}', png_bytes)

                zip_upload = SimpleUploadedFile('physics_graphs.zip', zip_buf.getvalue(), content_type='application/zip')
                jamb = ExamType.objects.get(slug='jamb')
                resp = self.client.post(reverse('question_upload_portal'), {
                    'action': 'upload_csv',
                    'data_file': zip_upload,
                    'default_exam': jamb.id,
                    'default_subject': '',
                })
                self.assertEqual(resp.status_code, 302)

                q = Question.objects.get(question_text='Which velocity-time graph represents uniform acceleration?')
                self.assertTrue(bool(q.question_image))
                self.assertTrue(bool(q.option_a_image))
                self.assertTrue(bool(q.option_b_image))
                self.assertTrue(bool(q.option_c_image))
                self.assertTrue(bool(q.option_d_image))
                self.assertTrue(bool(q.explanation_image))
                self.assertTrue(q.has_diagram)
                self.assertEqual(len(q.get_options_detailed()), 4)

                # Verify Past Questions Study Bank renders question, option, and explanation diagrams
                qb_resp = self.client.get(reverse('question_bank'), {'q': 'velocity-time graph'})
                self.assertEqual(qb_resp.status_code, 200)
                self.assertContains(qb_resp, q.question_image.url)
                self.assertContains(qb_resp, q.option_b_image.url)
                self.assertContains(qb_resp, q.explanation_image.url)

                # Verify Django Admin HasDiagramFilter works
                admin_diag_resp = self.client.get(reverse('admin:classroom_question_changelist') + '?has_diagram=yes')
                self.assertEqual(admin_diag_resp.status_code, 200)
                self.assertContains(admin_diag_resp, 'Which velocity-time graph')

                # Test uploading plain CSV + multiple separate diagram_images files
                csv2 = (
                    'exam_type,subject,year,question_text,option_a,option_b,option_c,option_d,correct_option,question_image\n'
                    'waec,Biology,2022,"Identify part X in the cell diagram.",Nucleus,Vacuole,Ribosome,Mitochondrion,A,cell_x.png\n'
                ).encode('utf-8')
                resp2 = self.client.post(reverse('question_upload_portal'), {
                    'action': 'upload_csv',
                    'data_file': SimpleUploadedFile('bio.csv', csv2, content_type='text/csv'),
                    'diagram_images': [SimpleUploadedFile('cell_x.png', png_bytes, content_type='image/png')],
                    'default_exam': '',
                    'default_subject': '',
                })
                self.assertEqual(resp2.status_code, 302)
                q2 = Question.objects.get(question_text='Identify part X in the cell diagram.')
                self.assertTrue(bool(q2.question_image))

                # Test Single Question Form with image-only options and explanation diagram
                phy = Subject.objects.get(slug='physics')
                resp3 = self.client.post(reverse('question_upload_portal'), {
                    'action': 'single_question',
                    'exam_type': jamb.id,
                    'subject': phy.id,
                    'question_text': 'Select the correct magnetic field pattern.',
                    'correct_option': 'C',
                    'option_a_image': SimpleUploadedFile('mag_a.png', png_bytes, content_type='image/png'),
                    'option_b_image': SimpleUploadedFile('mag_b.png', png_bytes, content_type='image/png'),
                    'option_c_image': SimpleUploadedFile('mag_c.png', png_bytes, content_type='image/png'),
                    'option_d_image': SimpleUploadedFile('mag_d.png', png_bytes, content_type='image/png'),
                    'explanation_image': SimpleUploadedFile('mag_exp.png', png_bytes, content_type='image/png'),
                })
                self.assertEqual(resp3.status_code, 302)
                q3 = Question.objects.get(question_text='Select the correct magnetic field pattern.')
                self.assertTrue(bool(q3.option_c_image))
                self.assertTrue(bool(q3.explanation_image))
