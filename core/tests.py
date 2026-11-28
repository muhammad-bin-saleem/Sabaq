import json
from datetime import date
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from ai_assistant import services as ai_services
from ai_assistant.providers import AIError
from core.models import (AttendanceRecord, Assignment, Enrollment, LessonPage, Offering, Quiz,
                         QuizAttempt, StudentProfile, Submission)


class Demo(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)

    def login(self, name, pw):
        self.client.logout()
        self.assertTrue(self.client.login(username=name, password=pw))


class AccessTests(Demo):
    def test_each_role_lands_in_own_portal(self):
        for user, pw, dest in [('student', 'student123', '/student/'), ('teacher1', 'teacher123', '/teach/'),
                               ('admin', 'admin123', '/portal-admin/')]:
            self.login(user, pw)
            self.assertEqual(self.client.get('/').headers['Location'], dest)

    def test_portals_are_separate(self):
        self.login('student', 'student123')
        for url in ['/teach/', '/portal-admin/', '/portal-admin/approvals/']:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.login('teacher1', 'teacher123')
        for url in ['/student/', '/portal-admin/']:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_all_pages_render(self):
        o = Offering.objects.filter(teacher__username='teacher1').first()
        self.login('student', 'student123')
        lesson = LessonPage.objects.get(title='Variables and Data Types', path__startswith=o.cms_page.path)
        quiz = lesson.quiz
        a = o.assignments.first()
        for url in ['/student/', '/student/subjects/', '/student/assignments/', '/student/results/',
                    '/student/chatbot/', f'/offerings/{o.pk}/', f'/assignments/{a.pk}/', f'/quizzes/{quiz.pk}/',
                    lesson.url, '/announcements/', '/profile/']:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
        self.assertContains(self.client.get(lesson.url), 'AI summary')
        self.login('teacher1', 'teacher123')
        for url in ['/teach/', '/teach/sections/', '/teach/assistant/', f'/teach/{o.pk}/', f'/teach/{o.pk}/attendance/',
                    f'/teach/{o.pk}/gradebook/', f'/teach/assignment/{a.pk}/grade/', f'/teach/{o.pk}/assignment/new/',
                    f'/teach/{o.pk}/announce/', lesson.url, '/announcements/']:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.login('admin', 'admin123')
        sp = StudentProfile.objects.first()
        tp = User.objects.get(username='teacher1').teacher_profile
        for url in ['/portal-admin/', '/portal-admin/approvals/', '/portal-admin/students/', f'/portal-admin/students/{sp.pk}/',
                    '/portal-admin/teachers/', f'/portal-admin/teachers/{tp.pk}/', '/portal-admin/sections/',
                    f'/portal-admin/sections/{o.pk}/', '/portal-admin/notices/', lesson.url, '/announcements/']:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_teacher_cannot_open_other_teachers_section(self):
        other = Offering.objects.filter(teacher__username='teacher2').first()
        self.login('teacher1', 'teacher123')
        self.assertEqual(self.client.get(f'/teach/{other.pk}/').status_code, 403)
        self.assertEqual(self.client.get(f'/teach/{other.pk}/attendance/').status_code, 403)

    def test_student_cannot_open_unenrolled_content(self):
        other = Offering.objects.filter(program__code='BBAH').first()
        lesson = other.cms_page.get_children().first().specific
        self.login('student', 'student123')
        self.assertEqual(self.client.get(f'/offerings/{other.pk}/').status_code, 403)
        self.assertEqual(self.client.get(lesson.url).status_code, 403)

    def test_anonymous_redirected_to_login(self):
        r = self.client.get('/student/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login/', r.headers['Location'])


class SignupTests(Demo):
    BASE = {'first_name': 'New', 'last_name': 'Person', 'username': 'newbie', 'email': 'newbie@example.com',
            'password1': 'Str0ng!pass99', 'password2': 'Str0ng!pass99'}

    def test_teacher_needs_valid_code(self):
        dept = User.objects.get(username='teacher1').teacher_profile.department
        data = {**self.BASE, 'role': 'teacher', 'department': dept.pk, 'teacher_code': 'WRONG'}
        r = self.client.post('/signup/', data)
        self.assertContains(r, 'Invalid registration code')
        self.assertFalse(User.objects.filter(username='newbie').exists())

    def test_teacher_signup_is_pending_then_cannot_login(self):
        dept = User.objects.get(username='teacher1').teacher_profile.department
        data = {**self.BASE, 'role': 'teacher', 'department': dept.pk, 'teacher_code': 'ILM-TEACH-2026'}
        self.assertRedirects(self.client.post('/signup/', data), '/signup/done/')
        u = User.objects.get(username='newbie')
        self.assertEqual((u.role, u.approval_status), ('teacher', 'pending'))
        r = self.client.post('/login/', {'username': 'newbie', 'password': 'Str0ng!pass99'})
        self.assertContains(r, 'waiting for admin approval')

    def test_admin_approval_allows_login(self):
        dept = User.objects.get(username='teacher1').teacher_profile.department
        self.client.post('/signup/', {**self.BASE, 'role': 'teacher', 'department': dept.pk, 'teacher_code': 'ILM-TEACH-2026'})
        u = User.objects.get(username='newbie')
        self.login('admin', 'admin123')
        self.client.post('/portal-admin/approvals/', {'user_id': u.pk, 'action': 'approve'})
        self.client.logout()
        r = self.client.post('/login/', {'username': 'newbie', 'password': 'Str0ng!pass99'})
        self.assertRedirects(r, '/', fetch_redirect_response=False)

    def test_student_signup_pending_and_validates_fields(self):
        prog = StudentProfile.objects.first().program
        r = self.client.post('/signup/', {**self.BASE, 'role': 'student'})
        self.assertContains(r, 'Required for students')
        r = self.client.post('/signup/', {**self.BASE, 'role': 'student', 'roll_no': 'F26-5555', 'program': prog.pk, 'semester_no': 1})
        self.assertRedirects(r, '/signup/done/')
        self.assertEqual(User.objects.get(username='newbie').approval_status, 'pending')

    def test_duplicate_roll_number_rejected(self):
        sp = StudentProfile.objects.first()
        r = self.client.post('/signup/', {**self.BASE, 'role': 'student', 'roll_no': sp.roll_no, 'program': sp.program.pk, 'semester_no': 1})
        self.assertContains(r, 'already registered')

    def test_no_designation_or_qualification_fields(self):
        r = self.client.get('/signup/')
        self.assertNotContains(r, 'designation', html=False)
        self.assertNotContains(r, 'qualification', html=False)


class SyncTests(Demo):
    def setUp(self):
        self.login('student', 'student123')
        self.o = Offering.objects.filter(enrollments__student__username='student').first()
        self.a = self.o.assignments.first()
        self.quiz = Quiz.objects.get()

    def sync(self, items):
        return self.client.post('/api/sync/', json.dumps({'items': items}), content_type='application/json')

    def test_submission_sync_idempotent(self):
        item = {'type': 'submission', 'client_id': 'c1', 'assignment_id': self.a.pk, 'text': 'hello'}
        self.assertEqual(self.sync([item]).json()['synced'], ['c1'])
        self.assertEqual(self.sync([item]).json()['synced'], ['c1'])
        self.assertEqual(Submission.objects.filter(client_id='c1').count(), 1)

    def test_quiz_score_calculated_by_server(self):
        qs = list(self.quiz.questions.all())
        answers = {str(qs[0].id): qs[0].correct, str(qs[1].id): (qs[1].correct + 1) % 4}
        self.sync([{'type': 'quiz', 'client_id': 'q1', 'quiz_id': self.quiz.pk, 'answers': answers, 'score': 99}])
        att = QuizAttempt.objects.get(client_id='q1')
        self.assertEqual((att.score, att.total), (1, 3))

    def test_not_enrolled_rejected(self):
        other = Assignment.objects.filter(offering__program__code='BBAH').first() or Assignment.objects.exclude(offering=self.o).first()
        Enrollment.objects.filter(student__username='student').exclude(offering=self.o).delete()
        res = self.sync([{'type': 'submission', 'client_id': 'x', 'assignment_id': Assignment.objects.create(
            offering=Offering.objects.filter(program__code='BBAH').first(), title='t').pk, 'text': 'hi'}])
        self.assertEqual(res.json()['failed'], ['x'])

    def test_student_cannot_sync_attendance(self):
        res = self.sync([{'type': 'attendance', 'client_id': 'z', 'offering_id': self.o.pk, 'date': '2026-11-01', 'marks': {}}])
        self.assertEqual(res.json()['failed'], ['z'])

    def test_teacher_attendance_sync_and_replay(self):
        self.login('teacher1', 'teacher123')
        sid = self.o.enrollments.first().student_id
        item = {'type': 'attendance', 'client_id': 'at1', 'offering_id': self.o.pk, 'date': '2026-11-02', 'marks': {str(sid): False}}
        self.assertEqual(self.sync([item]).json()['synced'], ['at1'])
        item['marks'] = {str(sid): True}                       # replay with corrected mark overwrites
        self.sync([item])
        rec = AttendanceRecord.objects.get(session__offering=self.o, session__date=date(2026, 11, 2), student_id=sid)
        self.assertTrue(rec.present)

    def test_teacher_cannot_mark_other_section(self):
        other = Offering.objects.filter(teacher__username='teacher2').first()
        self.login('teacher1', 'teacher123')
        res = self.sync([{'type': 'attendance', 'client_id': 'q', 'offering_id': other.pk, 'date': '2026-11-02', 'marks': {}}])
        self.assertEqual(res.json()['failed'], ['q'])

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.sync([]).status_code, 401)


class CmsPermissionTests(Demo):
    def test_teacher_can_add_lesson_only_under_own_section(self):
        t1 = User.objects.get(username='teacher1')
        mine = Offering.objects.filter(teacher=t1).first().cms_page
        theirs = Offering.objects.filter(teacher__username='teacher2').first().cms_page
        self.login('teacher1', 'teacher123')
        self.assertEqual(self.client.get(reverse('wagtailadmin_pages:add', args=('core', 'lessonpage', mine.pk))).status_code, 200)
        r = self.client.get(reverse('wagtailadmin_pages:add', args=('core', 'lessonpage', theirs.pk)))
        self.assertNotEqual(r.status_code, 200)

    def test_student_cannot_open_cms(self):
        self.login('student', 'student123')
        self.assertNotEqual(self.client.get('/cms/').status_code, 200)

    def test_new_section_gets_cms_page(self):
        o = Offering.objects.first()
        self.assertTrue(hasattr(o, 'cms_page'))


GOOD = json.dumps({'summary': 'S', 'questions': [{'text': 'q', 'options': list('abcd'), 'correct': 1}]})


class AITests(Demo):
    def test_parse_variants(self):
        self.assertEqual(ai_services.parse_pack(GOOD)['questions'][0]['correct'], 1)
        self.assertEqual(ai_services.parse_pack('```json\n' + GOOD + '\n```')['summary'], 'S')
        for bad in ['nope', '{"summary":"x","questions":[]}', '{"summary":"x","questions":[{"text":"q","options":["a"],"correct":0}]}']:
            with self.assertRaises(AIError):
                ai_services.parse_pack(bad)

    @override_settings(AI_API_KEY='')
    def test_no_key_message(self):
        self.login('student', 'student123')
        r = self.client.post('/ai/chat/', json.dumps({'message': 'hi'}), content_type='application/json')
        self.assertEqual(r.status_code, 503)
        self.assertIn('not configured', r.json()['error'])

    def test_chat_uses_lesson_context_and_saves_history(self):
        self.login('student', 'student123')
        lesson = LessonPage.objects.get(title='Variables and Data Types', path__startswith=Offering.objects.filter(teacher__username='teacher1').first().cms_page.path)
        with patch('ai_assistant.services.generate', return_value='Hello!') as g:
            r = self.client.post('/ai/chat/', json.dumps({'message': 'Explain', 'lesson_id': lesson.pk}), content_type='application/json')
        self.assertEqual(r.json()['reply'], 'Hello!')
        self.assertIn('What is a variable', g.call_args[0][0])        # lesson text was put in the system prompt
        h = self.client.get(f'/ai/chat/history/?lesson_id={lesson.pk}').json()['messages']
        self.assertEqual([m['role'] for m in h], ['user', 'assistant'])

    def test_chat_blocked_for_unenrolled_course(self):
        other = Offering.objects.filter(program__code='BBAH').first()
        self.login('student', 'student123')
        r = self.client.post('/ai/chat/', json.dumps({'message': 'hi', 'offering_id': other.pk}), content_type='application/json')
        self.assertEqual(r.status_code, 403)

    @override_settings(AI_CHATS_PER_HOUR=2)
    def test_rate_limit(self):
        self.login('student', 'student123')
        with patch('ai_assistant.services.generate', return_value='ok'):
            codes = [self.client.post('/ai/chat/', json.dumps({'message': 'hi'}), content_type='application/json').status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 503])

    def test_teacher_generate_pack(self):
        t1 = User.objects.get(username='teacher1')
        lesson = LessonPage.objects.get(title='Loops', path__startswith=Offering.objects.filter(teacher=t1).first().cms_page.path)
        self.login('teacher1', 'teacher123')
        with patch('ai_assistant.services.generate', return_value=GOOD):
            r = self.client.post(f'/teach/lesson/{lesson.pk}/ai/')
        self.assertEqual(r.status_code, 302)
        lesson.refresh_from_db()
        self.assertEqual(lesson.ai_summary, 'S')
        self.assertEqual(lesson.quiz.questions.count(), 1)

    def test_other_teacher_cannot_generate(self):
        t1 = User.objects.get(username='teacher1')
        lesson = LessonPage.objects.get(title='Loops', path__startswith=Offering.objects.filter(teacher=t1).first().cms_page.path)
        self.login('teacher2', 'teacher123')
        self.assertEqual(self.client.post(f'/teach/lesson/{lesson.pk}/ai/').status_code, 403)
