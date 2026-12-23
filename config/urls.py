from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from classroom import views as classroom_views

urlpatterns = [
    # Admin-only Classroom Document & Question Upload Portal
    path('admin/classroom/upload/', classroom_views.question_upload_portal, name='question_upload_portal'),
    path('admin/classroom/upload/template/csv/', classroom_views.download_csv_template, name='download_csv_template'),
    path('admin/classroom/upload/template/json/', classroom_views.download_json_template, name='download_json_template'),
    path('admin/classroom/upload/template/zip/', classroom_views.download_zip_template, name='download_zip_template'),
    path('admin/classroom/upload/parse-pdf/', classroom_views.parse_pdf_upload, name='parse_pdf_upload'),
    path('admin/classroom/upload/commit/', classroom_views.commit_parsed_questions, name='commit_parsed_questions'),
    path('admin/', admin.site.urls),
    path('', include('blog.urls')),
    path('scholarship/', include('scholarship.urls')),
    path('classroom/', include('classroom.urls')),
    path('admissions/', include('admissions.urls')),
    path('accounts/', include('accounts.urls')),
    path('accounts/', include('django.contrib.auth.urls')),
    path('api/', include('blog.api_urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler404 = 'blog.views.error_404'
handler500 = 'blog.views.error_500'

handler400 = 'blog.views.error_400'
handler403 = 'blog.views.error_403'
