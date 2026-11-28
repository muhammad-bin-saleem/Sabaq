from datetime import date

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from ai_assistant import services as ai_services
from ai_assistant.providers import AIError

from .. import services
from ..decorators import role_required
from ..forms import AnnouncementForm, AssignmentForm
from ..models import (Assignment, AttendanceSession, LessonPage, Offering, Question, Quiz, Submission)

__all__ = ['teacher_home', 'teacher_sections', 't_offering', 'lesson_ai', 'assignment_new',
           'assignment_grade', 'announce', 'attendance_take', 'gradebook', 'teacher_chat']


def _my_sections(user):
    return Offering.objects.filter(teacher=user).select_related('subject', 'term', 'program')


def _own_offering(request, pk):
    off = get_object_or_404(Offering, pk=pk)
    if not services.can_teach(request.user, off):
        raise PermissionDenied
    return off


@role_required('teacher')
def teacher_home(request):
    u = request.user
    current = list(_my_sections(u).filter(term__is_current=True))
    ids = [o.id for o in current]
    cards = []
    for o in current:
        cards.append({'o': o, 'students': o.enrollments.count(), 'att': services.section_attendance_avg(o),
                      'lessons': o.cms_page.get_children().live().count() if hasattr(o, 'cms_page') else 0})
    to_grade = Submission.objects.filter(assignment__offering__in=ids, marks__isnull=True)\
        .select_related('student', 'assignment__offering__subject')
    stats = {'sections': len(current), 'students': sum(c['students'] for c in cards),
             'to_grade': to_grade.count(), 'assignments': Assignment.objects.filter(offering__in=ids).count()}
    return render(request, 'teacher/home.html', {'cards': cards, 'to_grade': to_grade[:6], 'stats': stats,
                                                  'today': date.today()})


@role_required('teacher')
def teacher_sections(request):
    return render(request, 'teacher/sections.html', {
        'current': _my_sections(request.user).filter(term__is_current=True),
        'past': _my_sections(request.user).filter(term__is_current=False)})


@role_required('teacher')
def t_offering(request, pk):
    off = _own_offering(request, pk)
    page = getattr(off, 'cms_page', None)
    lessons = []
    add_url = None
    if page:
        add_url = reverse('wagtailadmin_pages:add', args=('core', 'lessonpage', page.pk))
        for p in page.get_children().specific():
            lessons.append({'p': p, 'quiz': getattr(p, 'quiz', None),
                            'edit_url': reverse('wagtailadmin_pages:edit', args=(p.pk,))})
    students = off.enrollments.select_related('student__student_profile').order_by('student__student_profile__roll_no')
    return render(request, 'teacher/offering.html', {
        'o': off, 'lessons': lessons, 'add_url': add_url, 'students': students,
        'assignments': off.assignments.all(), 'notices': off.announcements.all()[:6],
        'offline_urls': [f'/teach/{pk}/attendance/'], 'att': services.section_attendance_avg(off)})


@role_required('teacher')
@require_POST
def lesson_ai(request, pk):
    lesson = get_object_or_404(LessonPage, pk=pk)
    off = lesson.offering
    if not services.can_teach(request.user, off):
        raise PermissionDenied
    try:
        data = ai_services.generate_lesson_pack(lesson)
    except AIError as e:
        messages.error(request, f'AI could not run: {e}')
        return redirect('t_offering', pk=off.pk)
    lesson.ai_summary = data['summary']
    lesson.save_revision().publish() if lesson.live else lesson.save()
    quiz, _ = Quiz.objects.get_or_create(lesson=lesson)
    quiz.questions.all().delete()
    for q in data['questions']:
        Question.objects.create(quiz=quiz, text=q['text'], options=q['options'], correct=q['correct'])
    messages.success(request, f'✨ AI created a summary and {len(data["questions"])} quiz questions for "{lesson.title}".')
    return redirect('t_offering', pk=off.pk)


def _form_page(request, form_class, title, back, save):
    form = form_class(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        save(form)
        messages.success(request, 'Saved.')
        return redirect(back)
    return render(request, 'shared/form.html', {'form': form, 'title': title, 'back': back})


@role_required('teacher')
def assignment_new(request, pk):
    off = _own_offering(request, pk)

    def save(form):
        obj = form.save(commit=False)
        obj.offering = off
        obj.save()
    return _form_page(request, AssignmentForm, f'New assignment: {off.label}', f'/teach/{pk}/', save)


@role_required('teacher')
def announce(request, pk):
    off = _own_offering(request, pk)

    def save(form):
        obj = form.save(commit=False)
        obj.offering, obj.author = off, request.user
        obj.save()
    return _form_page(request, AnnouncementForm, f'Announcement for {off.label}', f'/teach/{pk}/', save)


@role_required('teacher')
def assignment_grade(request, pk):
    a = get_object_or_404(Assignment, pk=pk)
    off = _own_offering(request, a.offering_id)
    if request.method == 'POST':
        for sub in a.submissions.all():
            raw = request.POST.get(f'marks_{sub.id}', '').strip()
            if raw != '':
                try:
                    val = float(raw)
                except ValueError:
                    val = None
                if val is not None and 0 <= val <= a.max_marks:
                    sub.marks = val
            sub.feedback = request.POST.get(f'feedback_{sub.id}', sub.feedback)
            sub.save()
        messages.success(request, 'Marks saved.')
        return redirect('assignment_grade', pk=pk)
    subs = a.submissions.select_related('student__student_profile').order_by('student__student_profile__roll_no')
    missing = off.enrollments.exclude(student__in=[s.student_id for s in subs]).select_related('student')
    return render(request, 'teacher/grade.html', {'a': a, 'o': off, 'subs': subs, 'missing': missing})


@role_required('teacher')
def attendance_take(request, pk):
    off = _own_offering(request, pk)
    try:
        day = date.fromisoformat(request.GET.get('date', ''))
    except ValueError:
        day = date.today()
    students = off.enrollments.select_related('student__student_profile').order_by('student__student_profile__roll_no')
    sess = AttendanceSession.objects.filter(offering=off, date=day).first()
    existing = {r.student_id: r.present for r in sess.records.all()} if sess else {}
    rows = [{'e': e, 'present': existing.get(e.student_id, True)} for e in students]
    return render(request, 'teacher/attendance.html', {
        'o': off, 'rows': rows, 'day': day, 'saved': bool(sess), 'past': off.attendance_sessions.all()[:8]})


@role_required('teacher')
def gradebook(request, pk):
    off = _own_offering(request, pk)
    assignments = list(off.assignments.all())
    rows = []
    for e in off.enrollments.select_related('student__student_profile').order_by('student__student_profile__roll_no'):
        cells = [Submission.objects.filter(assignment=a, student=e.student).first() for a in assignments]
        rows.append({'e': e, 'cells': cells, 'att': services.attendance_summary(e.student, off),
                     'summary': services.marks_summary(e.student, off)})
    return render(request, 'teacher/gradebook.html', {'o': off, 'assignments': assignments, 'rows': rows})


@role_required('teacher')
def teacher_chat(request):
    return render(request, 'teacher/chat.html', {'offerings': _my_sections(request.user)})
