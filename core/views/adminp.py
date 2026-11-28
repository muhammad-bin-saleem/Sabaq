from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User

from .. import services
from ..decorators import role_required
from ..forms import AnnouncementForm
from ..models import (Announcement, Assignment, Department, Enrollment, Offering, Program,
                      QuizAttempt, StudentProfile, Submission, TeacherProfile)

__all__ = ['admin_home', 'admin_approvals', 'admin_students', 'admin_student', 'admin_teachers',
           'admin_teacher', 'admin_offerings', 'admin_offering', 'admin_announce']


@role_required('admin')
def admin_home(request):
    today = date.today()
    students = User.objects.filter(role='student')
    teachers = User.objects.filter(role='teacher')
    stats = {
        'students': students.filter(approval_status='approved').count(),
        'teachers': teachers.filter(approval_status='approved').count(),
        'programs': Program.objects.count(),
        'sections': Offering.objects.filter(term__is_current=True).count(),
        'pending': User.objects.filter(approval_status='pending').count(),
        'submissions': Submission.objects.count(),
    }
    per_program = list(Program.objects.annotate(n=Count('students')).values('code', 'n').order_by('-n'))
    top = max([p['n'] for p in per_program] or [1]) or 1
    for p in per_program:
        p['pct'] = round(p['n'] * 100 / top)
    days = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        days.append({'label': d.strftime('%a'), 'n': Submission.objects.filter(submitted_at__date=d).count()})
    dmax = max([d['n'] for d in days] or [1]) or 1
    for d in days:
        d['pct'] = round(d['n'] * 100 / dmax) if d['n'] else 4
    sections = []
    for o in Offering.objects.filter(term__is_current=True).select_related('subject', 'program', 'teacher')[:8]:
        sections.append({'o': o, 'students': o.enrollments.count(), 'att': services.section_attendance_avg(o)})
    return render(request, 'adminp/home.html', {
        'stats': stats, 'per_program': per_program, 'days': days, 'sections': sections,
        'pending': User.objects.filter(approval_status='pending').order_by('-date_joined')[:5],
        'recent': User.objects.exclude(is_superuser=True).order_by('-date_joined')[:6],
        'teacher_code': settings.TEACHER_SIGNUP_CODE})


@role_required('admin')
def admin_approvals(request):
    if request.method == 'POST':
        user = get_object_or_404(User, pk=request.POST.get('user_id'))
        action = request.POST.get('action')
        if action in ('approve', 'reject'):
            user.approval_status = 'approved' if action == 'approve' else 'rejected'
            user.save()
            messages.success(request, f'{user.display_name} was {user.approval_status}.')
        return redirect('admin_approvals')
    pending = User.objects.filter(approval_status='pending').order_by('date_joined')\
        .select_related('student_profile__program', 'teacher_profile__department')
    decided = User.objects.filter(approval_status__in=['approved', 'rejected']).exclude(is_superuser=True)\
        .order_by('-date_joined')[:8]
    return render(request, 'adminp/approvals.html', {'pending': pending, 'decided': decided})


@role_required('admin')
def admin_students(request):
    q = request.GET.get('q', '').strip()
    prog = request.GET.get('program', '')
    qs = StudentProfile.objects.select_related('user', 'program').order_by('roll_no')
    if q:
        qs = qs.filter(Q(roll_no__icontains=q) | Q(user__first_name__icontains=q) |
                       Q(user__last_name__icontains=q) | Q(user__username__icontains=q))
    if prog:
        qs = qs.filter(program_id=prog)
    return render(request, 'adminp/students.html', {'profiles': qs, 'programs': Program.objects.all(),
                                                    'q': q, 'prog': prog})


@role_required('admin')
def admin_student(request, pk):
    sp = get_object_or_404(StudentProfile.objects.select_related('user', 'program'), pk=pk)
    rows = []
    for o in Offering.objects.filter(enrollments__student=sp.user).select_related('subject', 'teacher', 'term'):
        rows.append({'o': o, 'att': services.attendance_summary(sp.user, o), 'marks': services.marks_summary(sp.user, o)})
    return render(request, 'adminp/student.html', {
        'sp': sp, 'rows': rows,
        'subs': Submission.objects.filter(student=sp.user).select_related('assignment__offering__subject')[:8],
        'attempts': QuizAttempt.objects.filter(student=sp.user).select_related('quiz__lesson')[:8]})


@role_required('admin')
def admin_teachers(request):
    q = request.GET.get('q', '').strip()
    qs = TeacherProfile.objects.select_related('user', 'department')
    if q:
        qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__username__icontains=q))
    items = [{'t': t, 'sections': Offering.objects.filter(teacher=t.user, term__is_current=True).count()} for t in qs]
    return render(request, 'adminp/teachers.html', {'items': items, 'q': q})


@role_required('admin')
def admin_teacher(request, pk):
    tp = get_object_or_404(TeacherProfile.objects.select_related('user', 'department'), pk=pk)
    rows = []
    for o in Offering.objects.filter(teacher=tp.user).select_related('subject', 'program', 'term'):
        rows.append({'o': o, 'students': o.enrollments.count(), 'att': services.section_attendance_avg(o),
                     'lessons': o.cms_page.get_children().count() if hasattr(o, 'cms_page') else 0,
                     'assignments': o.assignments.count()})
    return render(request, 'adminp/teacher.html', {'tp': tp, 'rows': rows})


@role_required('admin')
def admin_offerings(request):
    q = request.GET.get('q', '').strip()
    qs = Offering.objects.select_related('subject', 'program', 'teacher', 'term')
    if q:
        qs = qs.filter(Q(subject__code__icontains=q) | Q(subject__title__icontains=q) | Q(program__code__icontains=q))
    items = [{'o': o, 'students': o.enrollments.count()} for o in qs]
    return render(request, 'adminp/offerings.html', {'items': items, 'q': q})


@role_required('admin')
def admin_offering(request, pk):
    off = get_object_or_404(Offering.objects.select_related('subject', 'program', 'teacher', 'term'), pk=pk)
    lessons = []
    if hasattr(off, 'cms_page'):
        for p in off.cms_page.get_children().specific():
            lessons.append({'p': p, 'quiz': getattr(p, 'quiz', None)})
    students = off.enrollments.select_related('student__student_profile')
    rows = [{'e': e, 'att': services.attendance_summary(e.student, off), 'marks': services.marks_summary(e.student, off)}
            for e in students]
    assignments = [{'a': a, 'n': a.submissions.count(), 'graded': a.submissions.filter(marks__isnull=False).count()}
                   for a in off.assignments.all()]
    return render(request, 'adminp/offering.html', {
        'o': off, 'lessons': lessons, 'rows': rows, 'assignments': assignments,
        'att': services.section_attendance_avg(off), 'notices': off.announcements.all()[:5]})


@role_required('admin')
def admin_announce(request):
    form = AnnouncementForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        a = form.save(commit=False)
        a.author, a.offering = request.user, None
        a.save()
        messages.success(request, 'Notice sent to the whole university.')
        return redirect('admin_announce')
    return render(request, 'adminp/announce.html', {
        'form': form, 'items': Announcement.objects.filter(offering__isnull=True)[:10]})
