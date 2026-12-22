from django.urls import path
from . import views

urlpatterns = [
    # Main Classroom Hub
    path('', views.classroom_hub, name='classroom_hub'),

    # Exam Setup Pages (matching Myschool-inspired structure)
    path('exam/jamb/', views.jamb_exam_setup, name='jamb_exam_setup'),
    path('exam/cbt/', views.cbt_exam_setup, name='cbt_exam_setup'),
    path('exam/<slug:exam_slug>/', views.cbt_exam_setup, name='exam_type_setup'),

    # Live CBT Session Flow
    path('session/start/', views.start_cbt_session, name='start_cbt_session'),
    path('session/<uuid:session_uuid>/', views.cbt_session, name='cbt_session'),
    path('session/<uuid:session_uuid>/answer/', views.save_cbt_answer, name='save_cbt_answer'),
    path('session/<uuid:session_uuid>/submit/', views.submit_cbt_session, name='submit_cbt_session'),
    path('session/<uuid:session_uuid>/result/', views.cbt_result, name='cbt_result'),
    path('session/<uuid:session_uuid>/retake-missed/', views.retake_missed_questions, name='retake_missed_questions'),

    # Past Questions Study Bank
    path('questions/', views.question_bank, name='question_bank'),
    path('questions/<int:pk>/discussion/', views.add_question_discussion, name='add_question_discussion'),
    path('questions/<int:pk>/bookmark/', views.toggle_question_bookmark, name='toggle_question_bookmark'),

    # Analytics & Leaderboard
    path('analytics/', views.classroom_analytics, name='classroom_analytics'),

    # Question Upload, PDF Parser, Templates & External API Sync
    path('upload/', views.question_upload_portal, name='question_upload_portal'),
    path('upload/template/csv/', views.download_csv_template, name='download_csv_template'),
    path('upload/template/json/', views.download_json_template, name='download_json_template'),
    path('upload/parse-pdf/', views.parse_pdf_upload, name='parse_pdf_upload'),
    path('upload/commit/', views.commit_parsed_questions, name='commit_parsed_questions'),
]
