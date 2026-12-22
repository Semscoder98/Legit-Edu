import io
import json
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from classroom.importers import (
    commit_questions,
    generate_csv_template_string,
    generate_json_template_string,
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
        )
        cls.student_user = User.objects.create_user(
            username='student1',
            password='Password123!',
        )

    def test_public_classroom_pages_load(self):
        urls = [
            reverse('home'),
            reverse('classroom_hub'),
            reverse('jamb_exam_setup'),
            reverse('cbt_exam_setup'),
            reverse('exam_type_setup', args=['waec']),
            reverse('exam_type_setup', args=['neco']),
            reverse('exam_type_setup', args=['post-utme']),
            reverse('question_bank'),
            reverse('classroom_analytics'),
            reverse('question_upload_portal'),
        ]
        for url in urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Failed loading {url}')

    def test_downloadable_templates_roundtrip(self):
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

        # Test CSV file upload through portal
        csv_bytes = generate_csv_template_string().encode('utf-8')
        upload_file = SimpleUploadedFile('sample.csv', csv_bytes, content_type='text/csv')
        resp = self.client.post(reverse('question_upload_portal'), {
            'action': 'upload_csv',
            'data_file': upload_file,
            'default_exam': jamb.id,
        })
        self.assertEqual(resp.status_code, 302)
