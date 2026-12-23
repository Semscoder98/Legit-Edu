from django.urls import path
from . import views

urlpatterns = [
    path('', views.admissions_hub, name='admissions_hub'),
    path('calculator/', views.aggregate_calculator, name='aggregate_calculator'),
    path('calculator/<slug:institution_slug>/', views.aggregate_calculator, name='institution_calculator'),
    path('eligibility/', views.eligibility_checker, name='eligibility_checker'),
    path('courses/<slug:course_slug>/', views.course_detail, name='course_detail'),
    path('advisor/', views.course_advisor, name='course_advisor'),
    path('grading/', views.grading_systems, name='grading_systems'),

    # JSON API Endpoints
    path('api/institution/<slug:slug>/offerings/', views.api_institution_offerings, name='api_institution_offerings'),
    path('api/calculate/', views.api_calculate_aggregate, name='api_calculate_aggregate'),
    path('api/course/<slug:slug>/', views.api_course_requirements, name='api_course_requirements'),
    path('api/eligibility/', views.api_check_eligibility, name='api_check_eligibility'),
    path('api/advisor/', views.api_advise_courses, name='api_advise_courses'),
]
