from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.shortcuts import redirect
from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.documents.blocks import DocumentChooserBlock
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageChooserBlock
from wagtail.models import Page


from accounts.models import User  # noqa: F401  (kept importable as core.models.User)


# ======================= ACADEMIC STRUCTURE =======================
class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=10, unique=True)

    def __str__(self):
        return f'{self.code} - {self.name}'


class Program(models.Model):
    """A degree, e.g. BS Computer Science."""
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=15, unique=True)
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='programs')
    total_semesters = models.PositiveSmallIntegerField(default=8)

    def __str__(self):
        return self.name


class Term(models.Model):
    """An academic session, e.g. Fall 2026."""
    name = models.CharField(max_length=50, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ['-start_date']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_current:
            Term.objects.exclude(pk=self.pk).update(is_current=False)

    def __str__(self):
        return self.name


class Subject(models.Model):
    code = models.CharField(max_length=15, unique=True)
    title = models.CharField(max_length=200)
    credit_hours = models.PositiveSmallIntegerField(default=3)
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='subjects')

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} {self.title}'


class StudentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='student_profile')
    roll_no = models.CharField(max_length=30, unique=True)
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name='students')
    semester_no = models.PositiveSmallIntegerField(default=1)

    def __str__(self):
        return f'{self.roll_no} {self.user.display_name}'


class TeacherProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='teacher_profile')
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name='teachers')

    def __str__(self):
        return self.user.display_name


class Offering(models.Model):
    """One class: subject + term + program/semester + section, taught by one teacher.
    Students enrol into offerings. This is what supports many programs and many teachers."""
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='offerings')
    term = models.ForeignKey(Term, on_delete=models.CASCADE, related_name='offerings')
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='offerings')
    semester_no = models.PositiveSmallIntegerField(default=1)
    section = models.CharField(max_length=5, default='A')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                related_name='offerings_taught', limit_choices_to={'role': 'teacher'})
    room = models.CharField(max_length=30, blank=True)
    schedule = models.CharField(max_length=100, blank=True, help_text='e.g. Mon/Wed 9:00-10:30')

    class Meta:
        unique_together = ('subject', 'term', 'program', 'section')
        ordering = ['subject__code', 'section']

    @property
    def label(self):
        return f'{self.subject.code} {self.subject.title}'

    @property
    def short(self):
        return f'{self.program.code}-{self.semester_no}{self.section}'

    def __str__(self):
        return f'{self.label} ({self.short}) - {self.term}'


class Enrollment(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='enrollments', limit_choices_to={'role': 'student'})
    offering = models.ForeignKey(Offering, on_delete=models.CASCADE, related_name='enrollments')
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'offering')

    def __str__(self):
        return f'{self.student.username} -> {self.offering.label}'


# ======================= WAGTAIL: COURSE CONTENT =======================
class VideoBlock(blocks.StructBlock):
    title = blocks.CharBlock(required=False)
    youtube_url = blocks.URLBlock(required=False, help_text='Paste a YouTube link (needs internet to play)')
    video_file = DocumentChooserBlock(required=False, help_text='...or upload an MP4/WebM video')

    def clean(self, value):
        result = super().clean(value)
        if not result.get('youtube_url') and not result.get('video_file'):
            raise blocks.StructBlockValidationError(
                block_errors={'youtube_url': ValidationError('Add a YouTube link or upload a video file.')})
        return result

    class Meta:
        icon = 'media'
        label = 'Video'
        template = 'core/blocks/video.html'


class SlidesBlock(blocks.StructBlock):
    title = blocks.CharBlock(help_text='e.g. Week 3 slides')
    file = DocumentChooserBlock(help_text='Upload a PDF (shows in the page) or PPT/PPTX (download)')

    class Meta:
        icon = 'doc-full'
        label = 'Lecture slides / document'
        template = 'core/blocks/slides.html'


class CalloutBlock(blocks.StructBlock):
    kind = blocks.ChoiceBlock(choices=[('info', 'Info'), ('tip', 'Tip'), ('warning', 'Important')], default='info')
    text = blocks.RichTextBlock(features=['bold', 'italic', 'link', 'ol', 'ul'])

    class Meta:
        icon = 'help'
        label = 'Callout box'
        template = 'core/blocks/callout.html'


class CodeBlock(blocks.StructBlock):
    language = blocks.CharBlock(required=False, help_text='e.g. python')
    code = blocks.TextBlock()

    class Meta:
        icon = 'code'
        label = 'Code'
        template = 'core/blocks/code.html'


class LinkBlock(blocks.StructBlock):
    title = blocks.CharBlock()
    url = blocks.URLBlock()

    class Meta:
        icon = 'link'
        label = 'Useful link'
        template = 'core/blocks/link.html'


def lesson_blocks():
    return [
        ('heading', blocks.CharBlock(form_classname='title', icon='title', template='core/blocks/heading.html')),
        ('text', blocks.RichTextBlock(features=['h3', 'h4', 'bold', 'italic', 'ol', 'ul', 'link', 'code', 'hr'],
                                      icon='pilcrow')),
        ('image', ImageChooserBlock(template='core/blocks/image.html')),
        ('video', VideoBlock()),
        ('slides', SlidesBlock()),
        ('code', CodeBlock()),
        ('callout', CalloutBlock()),
        ('link', LinkBlock()),
    ]


class LearnIndexPage(Page):
    """Invisible parent of all section pages."""
    max_count = 1
    parent_page_types = ['wagtailcore.Page']
    subpage_types = ['core.OfferingPage']

    def serve(self, request, *args, **kwargs):
        return redirect('home')


class OfferingPage(Page):
    """The Wagtail page that belongs to one Offering (section). Lessons are its children."""
    offering = models.OneToOneField(Offering, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='cms_page')
    parent_page_types = ['core.LearnIndexPage']
    subpage_types = ['core.LessonPage']
    content_panels = Page.content_panels

    def serve(self, request, *args, **kwargs):
        return redirect('home')


class LessonPage(Page):
    intro = models.TextField(blank=True, help_text='One or two sentences shown at the top.')
    body = StreamField(lesson_blocks(), blank=True, help_text='Add text, images, video, slides...')
    ai_summary = models.TextField('AI summary', blank=True, help_text='Filled automatically by the AI button.')

    parent_page_types = ['core.OfferingPage']
    subpage_types = []
    content_panels = Page.content_panels + [FieldPanel('intro'), FieldPanel('body'), FieldPanel('ai_summary')]

    @property
    def offering(self):
        return self.get_parent().specific.offering

    def get_context(self, request, *args, **kwargs):
        ctx = super().get_context(request, *args, **kwargs)
        ctx['o'] = self.offering
        ctx['quiz'] = getattr(self, 'quiz', None)
        sibs = list(self.get_siblings().live().specific())
        idx = next((i for i, p in enumerate(sibs) if p.pk == self.pk), None)
        ctx['prev_lesson'] = sibs[idx - 1] if idx else None
        ctx['next_lesson'] = sibs[idx + 1] if idx is not None and idx + 1 < len(sibs) else None
        ctx['lesson_no'] = (idx or 0) + 1
        return ctx

    def serve(self, request, *args, **kwargs):
        from .services import can_view_offering
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login
            return redirect_to_login(request.get_full_path())
        off = self.offering
        if off is None or not can_view_offering(request.user, off):
            raise PermissionDenied
        return super().serve(request, *args, **kwargs)


# ======================= QUIZ =======================
class Quiz(models.Model):
    lesson = models.OneToOneField(LessonPage, on_delete=models.CASCADE, related_name='quiz')

    def __str__(self):
        return f'Quiz: {self.lesson.title}'


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField()
    options = models.JSONField()
    correct = models.PositiveSmallIntegerField()

    def __str__(self):
        return self.text[:60]


class QuizAttempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quiz_attempts')
    score = models.PositiveIntegerField()
    total = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    client_id = models.CharField(max_length=64, unique=True, null=True, blank=True)

    class Meta:
        ordering = ['-created_at']


# ======================= ASSIGNMENTS, ANNOUNCEMENTS, ATTENDANCE =======================
class Assignment(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.CASCADE, related_name='assignments')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    max_marks = models.PositiveIntegerField(default=10)

    class Meta:
        ordering = ['due_date', 'id']

    def __str__(self):
        return self.title


class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='submissions')
    text = models.TextField()
    submitted_at = models.DateTimeField(auto_now=True)
    client_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)

    class Meta:
        unique_together = ('assignment', 'student')
        ordering = ['-submitted_at']


class Announcement(models.Model):
    """offering = None means a university-wide notice (posted by an admin)."""
    offering = models.ForeignKey(Offering, on_delete=models.CASCADE, null=True, blank=True,
                                 related_name='announcements')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class AttendanceSession(models.Model):
    offering = models.ForeignKey(Offering, on_delete=models.CASCADE, related_name='attendance_sessions')
    date = models.DateField()

    class Meta:
        unique_together = ('offering', 'date')
        ordering = ['-date']


class AttendanceRecord(models.Model):
    session = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name='records')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='attendance_records')
    present = models.BooleanField(default=True)

    class Meta:
        unique_together = ('session', 'student')
