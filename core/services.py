"""Business rules. Used by the web pages AND by the offline sync, so the rules live in one place."""
from datetime import date as date_cls
from decimal import Decimal

from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404

from .models import (Assignment, AttendanceRecord, AttendanceSession, Enrollment, Offering,
                     Quiz, QuizAttempt, Submission)


# ---------- access rules ----------
def is_enrolled(user, offering):
    return Enrollment.objects.filter(student=user, offering=offering).exists()


def can_view_offering(user, offering):
    return (user.is_admin_role or offering.teacher_id == user.id
            or (user.role == 'student' and is_enrolled(user, offering)))


def can_teach(user, offering):
    return offering.teacher_id == user.id          # admins monitor; they don't edit


# ---------- student actions ----------
def save_submission(user, assignment_id, text, client_id=None):
    assignment = get_object_or_404(Assignment, pk=assignment_id)
    if not is_enrolled(user, assignment.offering):
        raise PermissionError('Not enrolled')
    if client_id and Submission.objects.filter(client_id=client_id).exists():
        return                                   # this offline item was already synced
    Submission.objects.update_or_create(
        assignment=assignment, student=user, defaults={'text': text, 'client_id': client_id})


def save_quiz_attempt(user, quiz_id, answers, client_id=None):
    """Marks are re-calculated here so a modified browser cannot fake a score."""
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    if not is_enrolled(user, quiz.lesson.offering):
        raise PermissionError('Not enrolled')
    if client_id and QuizAttempt.objects.filter(client_id=client_id).exists():
        return
    questions = list(quiz.questions.all())
    score = sum(1 for q in questions if answers.get(str(q.id)) == q.correct)
    QuizAttempt.objects.create(quiz=quiz, student=user, score=score, total=len(questions), client_id=client_id)


# ---------- teacher actions ----------
def save_attendance(user, offering_id, day, marks):
    """marks = {student_id: True/False}. Safe to replay: it overwrites that day."""
    offering = get_object_or_404(Offering, pk=offering_id)
    if not can_teach(user, offering):
        raise PermissionError('Not your section')
    session, _ = AttendanceSession.objects.get_or_create(offering=offering, date=day)
    enrolled = set(offering.enrollments.values_list('student_id', flat=True))
    for sid, present in marks.items():
        if int(sid) in enrolled:
            AttendanceRecord.objects.update_or_create(
                session=session, student_id=int(sid), defaults={'present': bool(present)})


# ---------- reports ----------
def attendance_summary(student, offering):
    qs = AttendanceRecord.objects.filter(session__offering=offering, student=student)
    total = qs.count()
    present = qs.filter(present=True).count()
    return {'present': present, 'total': total, 'percent': round(present * 100 / total) if total else None}


def marks_summary(student, offering):
    got, out_of = Decimal(0), 0
    for a in offering.assignments.all():
        sub = Submission.objects.filter(assignment=a, student=student).first()
        if sub and sub.marks is not None:
            got += sub.marks
            out_of += a.max_marks
    pct = round(float(got) * 100 / out_of) if out_of else None
    return {'obtained': got, 'out_of': out_of, 'percent': pct}


def assignment_status(assignment, submission, today=None):
    today = today or date_cls.today()
    if submission and submission.marks is not None:
        return 'graded'
    if submission:
        return 'submitted'
    if assignment.due_date and assignment.due_date < today:
        return 'overdue'
    return 'pending'


def section_attendance_avg(offering):
    total = AttendanceRecord.objects.filter(session__offering=offering).count()
    if not total:
        return None
    present = AttendanceRecord.objects.filter(session__offering=offering, present=True).count()
    return round(present * 100 / total)
