"""Adds the site name and the role-specific menu to every template."""
from django.conf import settings
from django.urls import reverse


def _items(user):
    if user.is_admin_role:
        return [
            ('Dashboard', 'admin_home', 'home', ['admin_home']),
            ('Approvals', 'admin_approvals', 'shield', ['admin_approvals']),
            ('Students', 'admin_students', 'users', ['admin_students', 'admin_student']),
            ('Teachers', 'admin_teachers', 'user', ['admin_teachers', 'admin_teacher']),
            ('Sections', 'admin_offerings', 'layers', ['admin_offerings', 'admin_offering']),
            ('Notices', 'admin_announce', 'bell', ['admin_announce']),
        ]
    if user.is_teacher:
        return [
            ('Dashboard', 'teacher_home', 'home', ['teacher_home']),
            ('My Sections', 'teacher_sections', 'layers', ['teacher_sections', 't_offering', 'attendance',
                                                          'gradebook', 'assignment_grade', 'lesson_new', 'assignment_new', 'announce']),
            ('AI Assistant', 'teacher_chat', 'sparkles', ['teacher_chat']),
            ('Notices', 'announcements', 'bell', ['announcements']),
            ('Profile', 'profile', 'user', ['profile']),
        ]
    return [
        ('Dashboard', 'student_home', 'home', ['student_home']),
        ('Subjects', 'student_subjects', 'book', ['student_subjects', 'offering_detail', 'lesson_detail']),
        ('Assignments', 'student_assignments', 'clipboard', ['student_assignments', 'assignment_detail']),
        ('Results', 'student_results', 'bar', ['student_results']),
        ('Chatbot', 'student_chat', 'sparkles', ['student_chat']),
        ('Notices', 'announcements', 'bell', ['announcements']),
        ('Profile', 'profile', 'user', ['profile']),
    ]


def site(request):
    ctx = {'SITE_NAME': settings.SITE_NAME, 'SITE_TAGLINE': settings.SITE_TAGLINE}
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        role = 'admin' if user.is_admin_role else user.role
        match = getattr(request, 'resolver_match', None)
        current = match.url_name if match else ''
        if current == 'wagtail_serve':          # a lesson page rendered by Wagtail
            current = 'lesson_detail' if user.is_student else 't_offering'
        nav = []
        for label, url_name, icon, names in _items(user):
            nav.append({'label': label, 'url': reverse(url_name), 'icon': icon,
                        'active': current in names})
        ctx.update(role=role, nav=nav)
        if role == 'admin':
            from .models import User
            ctx['pending_count'] = User.objects.filter(approval_status='pending').count()
    return ctx
