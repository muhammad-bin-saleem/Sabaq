import io
import json
import random
from datetime import date, timedelta

from django.core.files.base import ContentFile
from PIL import Image as PILImage, ImageDraw
from wagtail.documents.models import Document
from wagtail.images.models import Image as WImage

from django.core.management.base import BaseCommand

from accounts.models import User
from core.models import (Announcement, Assignment, AttendanceRecord, AttendanceSession, Department,
                         Enrollment, LessonPage, Offering, Program, Question, Quiz, StudentProfile,
                         Subject, Submission, TeacherProfile, Term)
from core.cms import ensure_offering_page


def lesson_body(heading, paras, tip=None, code=None, link=None, extra=None):
    blocks = [{'type': 'heading', 'value': heading}]
    for p in paras:
        blocks.append({'type': 'text', 'value': f'<p>{p}</p>'})
    if tip:
        blocks.append({'type': 'callout', 'value': {'kind': 'tip', 'text': f'<p>{tip}</p>'}})
    if code:
        blocks.append({'type': 'code', 'value': {'language': 'python', 'code': code}})
    if link:
        blocks.append({'type': 'link', 'value': {'title': link[0], 'url': link[1]}})
    blocks.extend(extra or [])
    return json.dumps(blocks)


def make_demo_image():
    """A small diagram image so the demo lesson shows an Image block."""
    img = PILImage.new('RGB', (900, 380), '#eef2ff')
    d = ImageDraw.Draw(img)
    for i, (label, color) in enumerate([('int  20', '#4f46e5'), ('float  99.5', '#06b6d4'), ('str  "Ali"', '#16a34a'), ('bool  True', '#d97706')]):
        x = 40 + i * 215
        d.rounded_rectangle([x, 120, x + 190, 260], radius=22, fill=color)
        d.text((x + 28, 182), label, fill='white')
    d.text((40, 40), 'Python data types', fill='#1e1b4b')
    buf = io.BytesIO(); img.save(buf, 'PNG')
    return buf.getvalue()


def make_demo_pdf():
    """A tiny 2-page PDF to act as 'lecture slides' (no extra libraries needed)."""
    def page(n, text):
        return f'BT /F1 28 Tf 72 700 Td ({text}) Tj ET'
    objs = []
    objs.append('<< /Type /Catalog /Pages 2 0 R >>')
    objs.append('<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>')
    objs.append('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 7 0 R >> >> >>')
    c1 = page(1, 'Week 1 - Variables and Data Types')
    objs.append(f'<< /Length {len(c1)} >>\nstream\n{c1}\nendstream')
    objs.append('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 6 0 R /Resources << /Font << /F1 7 0 R >> >> >>')
    c2 = page(2, 'int, float, str, bool')
    objs.append(f'<< /Length {len(c2)} >>\nstream\n{c2}\nendstream')
    objs.append('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    out = '%PDF-1.4\n'; offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out.encode())); out += f'{i} 0 obj\n{o}\nendobj\n'
    x = len(out.encode())
    out += f'xref\n0 {len(objs)+1}\n0000000000 65535 f \n' + ''.join(f'{o:010d} 00000 n \n' for o in offs)
    out += f'trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF'
    return out.encode()


class Command(BaseCommand):
    help = 'Creates a demo university: departments, programs, teachers, students, sections, lessons, marks.'

    def handle(self, *args, **opts):
        random.seed(7)
        admin, _ = User.objects.get_or_create(username='admin', defaults={
            'role': 'admin', 'is_superuser': True, 'is_staff': True, 'first_name': 'University', 'last_name': 'Admin',
            'email': 'admin@example.com'})
        admin.set_password('admin123'); admin.save()

        cs, _ = Department.objects.get_or_create(code='CS', defaults={'name': 'Computer Science'})
        bba, _ = Department.objects.get_or_create(code='BBA', defaults={'name': 'Business Administration'})
        bscs, _ = Program.objects.get_or_create(code='BSCS', defaults={'name': 'BS Computer Science', 'department': cs})
        bsse, _ = Program.objects.get_or_create(code='BSSE', defaults={'name': 'BS Software Engineering', 'department': cs})
        bbah, _ = Program.objects.get_or_create(code='BBAH', defaults={'name': 'BBA (Hons)', 'department': bba, 'total_semesters': 8})
        today = date.today()
        term, _ = Term.objects.get_or_create(name='Fall 2026', defaults={
            'start_date': date(2026, 9, 1), 'end_date': date(2027, 1, 15), 'is_current': True})

        def teacher(username, first, last, dept):
            u, c = User.objects.get_or_create(username=username, defaults={
                'first_name': first, 'last_name': last, 'role': 'teacher', 'email': f'{username}@example.com'})
            u.set_password('teacher123'); u.save()
            TeacherProfile.objects.get_or_create(user=u, defaults={'department': dept})
            return u

        t1 = teacher('teacher1', 'Ayesha', 'Khan', cs)
        t2 = teacher('teacher2', 'Hamza', 'Malik', cs)
        t3 = teacher('teacher3', 'Sana', 'Raza', bba)

        names = [('Ali', 'Raza'), ('Fatima', 'Noor'), ('Usman', 'Tariq'), ('Zainab', 'Iqbal'), ('Bilal', 'Ahmed'),
                 ('Hira', 'Saeed'), ('Hassan', 'Ali'), ('Maryam', 'Butt'), ('Daniyal', 'Shah'), ('Iqra', 'Farooq')]
        students = []
        for i, (f, l) in enumerate(names, 1):
            prog = bscs if i <= 4 else bsse if i <= 7 else bbah
            sem = 1 if i <= 7 else 2
            un = 'student' if i == 1 else f'student{i}'
            u, _ = User.objects.get_or_create(username=un, defaults={
                'first_name': f, 'last_name': l, 'email': f'{un}@example.com', 'role': 'student'})
            u.set_password('student123'); u.save()
            StudentProfile.objects.get_or_create(user=u, defaults={
                'roll_no': f'F26-{1000 + i}', 'program': prog, 'semester_no': sem})
            students.append(u)

        # two people waiting for approval (to demo the approval page)
        p1, c = User.objects.get_or_create(username='newteacher', defaults={
            'first_name': 'Kamran', 'last_name': 'Aziz', 'email': 'kamran@example.com', 'role': 'teacher', 'approval_status': 'pending'})
        if c:
            p1.set_password('teacher123'); p1.save(); TeacherProfile.objects.create(user=p1, department=cs)
        p2, c = User.objects.get_or_create(username='newstudent', defaults={
            'first_name': 'Sadia', 'last_name': 'Anwar', 'email': 'sadia@example.com', 'role': 'student', 'approval_status': 'pending'})
        if c:
            p2.set_password('student123'); p2.save()
            StudentProfile.objects.create(user=p2, roll_no='F26-1099', program=bscs, semester_no=1)

        def subj(code, title, dept, ch=3):
            return Subject.objects.get_or_create(code=code, defaults={'title': title, 'department': dept, 'credit_hours': ch})[0]

        pf = subj('CS-101', 'Programming Fundamentals', cs)
        dm = subj('CS-102', 'Discrete Mathematics', cs)
        ds = subj('CS-201', 'Data Structures', cs)
        ma = subj('BA-101', 'Principles of Management', bba)

        def off(subject, program, sem, section, teacher_, room, sched):
            return Offering.objects.get_or_create(subject=subject, term=term, program=program, section=section, defaults={
                'semester_no': sem, 'teacher': teacher_, 'room': room, 'schedule': sched})[0]

        o1 = off(pf, bscs, 1, 'A', t1, 'C-12', 'Mon/Wed 9:00-10:30')
        o2 = off(pf, bsse, 1, 'A', t1, 'C-14', 'Tue/Thu 11:00-12:30')
        o3 = off(dm, bscs, 1, 'A', t2, 'B-05', 'Mon/Wed 11:00-12:30')
        o4 = off(ma, bbah, 2, 'A', t3, 'D-02', 'Tue/Thu 9:00-10:30')
        o5 = off(ds, bsse, 1, 'A', t2, 'B-07', 'Fri 9:00-12:00')

        for o in (o1, o2, o3, o4, o5):
            for sp in StudentProfile.objects.filter(program=o.program, semester_no=o.semester_no, user__approval_status='approved'):
                Enrollment.objects.get_or_create(student=sp.user, offering=o)

        # ---- lessons (Wagtail pages with StreamField) ----
        def lesson(o, title, intro, body):
            parent = ensure_offering_page(o)
            if parent.get_children().filter(title=title).exists():
                return parent.get_children().get(title=title).specific
            return parent.add_child(instance=LessonPage(title=title, intro=intro, body=body))

        image = WImage.objects.filter(title='Python data types').first()
        if not image:
            image = WImage(title='Python data types', file=ContentFile(make_demo_image(), name='data-types.png'))
            image.save()
        doc = Document.objects.filter(title='Week 1 slides').first()
        if not doc:
            doc = Document(title='Week 1 slides', file=ContentFile(make_demo_pdf(), name='week1-slides.pdf'))
            doc.save()
        l1 = lesson(o1, 'Variables and Data Types', 'How programs store information.', lesson_body(
            'What is a variable?',
            ['A <b>variable</b> is a name that stores a value. In Python you create one by assigning: <code>age = 20</code>.',
             'Common data types are <b>int</b> (whole numbers), <b>float</b> (decimals), <b>str</b> (text) and <b>bool</b> (True or False). Python decides the type automatically and <code>type()</code> tells you which one a value is.'],
            tip='Use clear names like <b>student_name</b> instead of <b>x</b>.',
            code='age = 20\nprice = 99.5\nname = "Ali"\nprint(type(age), type(price), type(name))',
            extra=[{'type': 'image', 'value': image.pk},
                   {'type': 'slides', 'value': {'title': 'Week 1 lecture slides', 'file': doc.pk}},
                   {'type': 'video', 'value': {'title': 'Python for beginners (replace with your own video)',
                                               'youtube_url': 'https://www.youtube.com/watch?v=kqtD5dpn9C8', 'video_file': None}}]))
        l1.ai_summary = ('Variables store values and Python infers their type automatically. The main types are int, '
                         'float, str and bool, and type() tells you which one a value is.')
        l1.save_revision().publish()
        l2 = lesson(o1, 'Loops', 'Repeating work with for and while.', lesson_body(
            'Repeating code',
            ['A <b>for</b> loop repeats code for each item in a sequence. A <b>while</b> loop repeats as long as a condition is True.'],
            code='for i in range(3):\n    print(i)   # prints 0, 1, 2'))
        lesson(o1, 'Functions', 'Reusable blocks of code.', lesson_body('Functions', ['A function groups code under a name so you can reuse it.'],
                code='def greet(name):\n    return "Hello " + name'))
        lesson(o2, 'Variables and Data Types', 'How programs store information.', lesson_body('Variables', ['A variable stores a value.']))
        lesson(o3, 'Sets and Logic', 'The language of mathematics.', lesson_body(
            'Sets', ['A <b>set</b> is a collection of distinct objects. Union combines sets; intersection keeps shared elements.'],
            tip='Draw a Venn diagram to check your answer.'))
        lesson(o4, 'What is Management?', 'The four functions of management.', lesson_body(
            'Planning, organizing, leading, controlling',
            ['Management is the process of reaching goals through people and resources. The classic functions are planning, organizing, leading and controlling.']))
        lesson(o5, 'Arrays and Lists', 'Storing many values.', lesson_body('Arrays', ['An array stores items in order so you can access them by index.']))

        quiz, made = Quiz.objects.get_or_create(lesson=l1)
        if made:
            for t, o_, c_ in [('What does a variable do?', ['Stores a value', 'Prints text', 'Deletes data', 'Runs a loop'], 0),
                              ('Which type holds decimal numbers?', ['int', 'float', 'str', 'bool'], 1),
                              ("Which function shows a value's type?", ['len()', 'print()', 'type()', 'range()'], 2)]:
                Question.objects.create(quiz=quiz, text=t, options=o_, correct=c_)

        # ---- assignments, submissions, attendance ----
        a1, _ = Assignment.objects.get_or_create(offering=o1, title='Write about variables', defaults={
            'description': 'In your own words, explain what a variable is and give two examples.', 'due_date': today + timedelta(days=5), 'max_marks': 10})
        a2, _ = Assignment.objects.get_or_create(offering=o1, title='Loop practice', defaults={
            'description': 'Write a for loop that prints the table of 5.', 'due_date': today - timedelta(days=2), 'max_marks': 10})
        Assignment.objects.get_or_create(offering=o3, title='Set operations worksheet', defaults={
            'description': 'Solve the 10 questions on union, intersection and difference.', 'due_date': today + timedelta(days=8), 'max_marks': 20})

        enrolled = [e.student for e in Enrollment.objects.filter(offering=o1)]
        for i, s in enumerate(enrolled):
            if i < 3:
                Submission.objects.get_or_create(assignment=a2, student=s, defaults={
                    'text': 'for i in range(1, 11): print(5 * i)', 'marks': [9, 7, 8][i], 'feedback': 'Good work.' if i == 0 else ''})
        if enrolled:
            Submission.objects.get_or_create(assignment=a1, student=enrolled[1], defaults={'text': 'A variable is a named box that stores a value, e.g. x = 5.'})

        for o in (o1, o2, o3, o4, o5):
            studs = [e.student for e in Enrollment.objects.filter(offering=o)]
            for back in range(1, 9):
                d = today - timedelta(days=back * 2)
                sess, c = AttendanceSession.objects.get_or_create(offering=o, date=d)
                if c:
                    for s in studs:
                        AttendanceRecord.objects.create(session=sess, student=s, present=random.random() > 0.18)

        Announcement.objects.get_or_create(offering=None, title='Welcome to Fall 2026', defaults={
            'author': admin, 'body': 'Welcome back! Classes follow the published timetable. Use the app even without internet: save your subjects for offline use.'})
        Announcement.objects.get_or_create(offering=o1, title='Quiz next week', defaults={
            'author': t1, 'body': 'A short quiz on variables and data types will be held next Monday.'})

        self.stdout.write(self.style.SUCCESS(
            'Demo ready!  admin/admin123   teacher1/teacher123   student/student123   '
            '(pending: newteacher, newstudent)  Teacher signup code: see .env'))
