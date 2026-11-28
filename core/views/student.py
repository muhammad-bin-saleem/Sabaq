import json
from datetime import date

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .. import services
from ..decorators import role_of, role_required
from ..models import (Announcement, Assignment, AttendanceRecord, Offering, Quiz, Submission)

__all__ = ['student_home', 'student_subjects', 'offering_detail', 'student_assignments',
           'assignment_detail', 'quiz_take', 'student_results', 'student_chat']


def _my_offerings(user):
    return (Offering.objects.filter(enrollments__student=user)
            .select_related('subject', 'teacher', 'term', 'program').order_by('-term__start_date', 'subject__code'))


def _assignment_rows(user, offerings):
    rows = []
    for a in Assignment.objects.filter(offering__in=offerings).select_related('offering__subject'):
        sub = Submission.objects.filter(assignment=a, student=user).first()
        rows.append({'a': a, 's': sub, 'status': services.assignment_status(a, sub)})
    return rows


@role_required('student')
def student_home(request):
    u = request.user
    offerings = list(_my_offerings(u))
    cards = [{'o': o, 'att': services.attendance_summary(u, o), 'marks': services.marks_summary(u, o),
              'lessons': o.cms_page.get_children().live().count() if hasattr(o, 'cms_page') else 0}
             for o in offerings]
    rows = _assignment_rows(u, offerings)
    todo = sorted([r for r in rows if r['status'] in ('pending', 'overdue')],
                  key=lambda r: (r['a'].due_date or date.max))[:5]
    atts = [c['att']['percent'] for c in cards if c['att']['percent'] is not None]
    mks = [c['marks']['percent'] for c in cards if c['marks']['percent'] is not None]
    notices = Announcement.objects.filter(
        Q(offering__in=offerings) | Q(offering__isnull=True)).select_related('offering__subject')[:4]
    stats = {'subjects': len(offerings), 'todo': len([r for r in rows if r['status'] in ('pending', 'overdue')]),
             'attendance': round(sum(atts) / len(atts)) if atts else None,
             'marks': round(sum(mks) / len(mks)) if mks else None}
    return render(request, 'student/home.html', {'cards': cards, 'todo': todo, 'notices': notices,
                                                  'stats': stats, 'profile': getattr(u, 'student_profile', None)})


@role_required('student')
def student_subjects(request):
    cards = [{'o': o, 'att': services.attendance_summary(request.user, o),
              'marks': services.marks_summary(request.user, o)} for o in _my_offerings(request.user)]
    return render(request, 'student/subjects.html', {'cards': cards})


@role_required('student', 'teacher', 'admin')
def offering_detail(request, pk):
    off = get_object_or_404(Offering, pk=pk)
    role = role_of(request.user)
    if role == 'teacher':
        return redirect('t_offering', pk=pk)
    if role == 'admin':
        return redirect('admin_offering', pk=pk)
    if not services.is_enrolled(request.user, off):
        raise PermissionDenied
    lessons = []
    urls = [request.path]
    if hasattr(off, 'cms_page'):
        for p in off.cms_page.get_children().live().specific():
            quiz = getattr(p, 'quiz', None)
            lessons.append({'p': p, 'quiz': quiz})
            urls.append(p.url)
            if quiz:
                urls.append(f'/quizzes/{quiz.pk}/')
    rows = _assignment_rows(request.user, [off])
    urls += [f'/assignments/{r["a"].pk}/' for r in rows]
    recs = (AttendanceRecord.objects.filter(session__offering=off, student=request.user)
            .select_related('session').order_by('-session__date')[:15])
    return render(request, 'student/offering.html', {
        'o': off, 'lessons': lessons, 'rows': rows, 'recs': recs,
        'notices': off.announcements.all()[:6], 'offline_urls': urls,
        'att': services.attendance_summary(request.user, off),
        'marks': services.marks_summary(request.user, off)})


@role_required('student')
def student_assignments(request):
    rows = _assignment_rows(request.user, _my_offerings(request.user))
    rows.sort(key=lambda r: (r['a'].due_date or date.max))
    return render(request, 'student/assignments.html', {'rows': rows})


@role_required('student', 'teacher', 'admin')
def assignment_detail(request, pk):
    a = get_object_or_404(Assignment, pk=pk)
    if not services.can_view_offering(request.user, a.offering):
        raise PermissionDenied
    is_student = request.user.is_student
    existing = Submission.objects.filter(assignment=a, student=request.user).first() if is_student else None
    if request.method == 'POST' and is_student:            # fallback when JavaScript is off
        services.save_submission(request.user, pk, request.POST.get('text', ''))
        return redirect('assignment_detail', pk=pk)
    return render(request, 'student/assignment.html', {
        'a': a, 'o': a.offering, 'existing': existing, 'can_submit': is_student,
        'status': services.assignment_status(a, existing)})


@role_required('student', 'teacher', 'admin')
def quiz_take(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if not services.can_view_offering(request.user, quiz.lesson.offering):
        raise PermissionDenied
    data = [{'id': q.id, 'text': q.text, 'options': q.options, 'correct': q.correct}
            for q in quiz.questions.all()]
    best = None
    if request.user.is_student:
        att = quiz.attempts.filter(student=request.user).order_by('-score').first()
        best = att
    return render(request, 'student/quiz.html', {'quiz': quiz, 'o': quiz.lesson.offering,
                                                 'questions_data': data, 'can_submit': request.user.is_student,
                                                 'best': best})


@role_required('student')
def student_results(request):
    u = request.user
    rows = []
    for o in _my_offerings(u):
        subs = []
        for a in o.assignments.all():
            subs.append({'a': a, 's': Submission.objects.filter(assignment=a, student=u).first()})
        quizzes = []
        if hasattr(o, 'cms_page'):
            for p in o.cms_page.get_children().specific():
                q = getattr(p, 'quiz', None)
                if q:
                    best = q.attempts.filter(student=u).order_by('-score').first()
                    quizzes.append({'title': p.title, 'best': best})
        rows.append({'o': o, 'subs': subs, 'quizzes': quizzes, 'summary': services.marks_summary(u, o),
                     'att': services.attendance_summary(u, o)})
    return render(request, 'student/results.html', {'rows': rows})


@role_required('student')
def student_chat(request):
    return render(request, 'student/chat.html', {'offerings': _my_offerings(request.user)})
