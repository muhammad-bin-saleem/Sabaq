from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from core import views as v

urlpatterns = [
    path('manage/', admin.site.urls),                  # data manager (departments, programs, sections...)
    path('cms/', include(wagtailadmin_urls)),          # Wagtail editor (teachers write lessons here)
    path('documents/', include(wagtaildocs_urls)),

    path('', v.home, name='home'),
    path('login/', v.PortalLoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('signup/', v.signup, name='signup'),
    path('signup/done/', v.signup_done, name='signup_done'),
    path('password/', auth_views.PasswordChangeView.as_view(success_url='/profile/'), name='password_change'),

    # shared
    path('announcements/', v.announcements, name='announcements'),
    path('profile/', v.profile, name='profile'),

    # student portal
    path('student/', v.student_home, name='student_home'),
    path('student/subjects/', v.student_subjects, name='student_subjects'),
    path('student/assignments/', v.student_assignments, name='student_assignments'),
    path('student/results/', v.student_results, name='student_results'),
    path('student/chatbot/', v.student_chat, name='student_chat'),
    path('offerings/<int:pk>/', v.offering_detail, name='offering_detail'),
    path('assignments/<int:pk>/', v.assignment_detail, name='assignment_detail'),
    path('quizzes/<int:pk>/', v.quiz_take, name='quiz_take'),

    # teacher portal
    path('teach/', v.teacher_home, name='teacher_home'),
    path('teach/sections/', v.teacher_sections, name='teacher_sections'),
    path('teach/assistant/', v.teacher_chat, name='teacher_chat'),
    path('teach/<int:pk>/', v.t_offering, name='t_offering'),
    path('teach/<int:pk>/assignment/new/', v.assignment_new, name='assignment_new'),
    path('teach/<int:pk>/announce/', v.announce, name='announce'),
    path('teach/<int:pk>/attendance/', v.attendance_take, name='attendance'),
    path('teach/<int:pk>/gradebook/', v.gradebook, name='gradebook'),
    path('teach/assignment/<int:pk>/grade/', v.assignment_grade, name='assignment_grade'),
    path('teach/lesson/<int:pk>/ai/', v.lesson_ai, name='lesson_ai'),

    # admin portal
    path('portal-admin/', v.admin_home, name='admin_home'),
    path('portal-admin/approvals/', v.admin_approvals, name='admin_approvals'),
    path('portal-admin/students/', v.admin_students, name='admin_students'),
    path('portal-admin/students/<int:pk>/', v.admin_student, name='admin_student'),
    path('portal-admin/teachers/', v.admin_teachers, name='admin_teachers'),
    path('portal-admin/teachers/<int:pk>/', v.admin_teacher, name='admin_teacher'),
    path('portal-admin/sections/', v.admin_offerings, name='admin_offerings'),
    path('portal-admin/sections/<int:pk>/', v.admin_offering, name='admin_offering'),
    path('portal-admin/notices/', v.admin_announce, name='admin_announce'),

    # AI + offline
    path('ai/', include('ai_assistant.urls')),
    path('api/sync/', v.sync_api, name='sync_api'),
    path('sw.js', v.service_worker, name='sw'),
    path('manifest.webmanifest', v.manifest, name='manifest'),
    path('offline/', v.offline_page, name='offline'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Wagtail serves the lesson pages (/learn/...). It MUST stay last.
urlpatterns += [path('', include(wagtail_urls))]
