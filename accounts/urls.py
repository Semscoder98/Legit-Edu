from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.student_login, name='login'),
    path('register/', views.register, name='register'),
    path('logout/', views.student_logout, name='logout'),
    path('dashboard/', views.student_dashboard, name='student_dashboard'),
]
