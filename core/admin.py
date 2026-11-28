from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin

from accounts.models import User

from .models import (Announcement, Assignment, AttendanceRecord, AttendanceSession, Department,
                     Enrollment, Offering, Program, Question, Quiz, QuizAttempt, StudentProfile,
                     Subject, Submission, TeacherProfile, Term)


class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    extra = 0


class TeacherProfileInline(admin.StackedInline):
    model = TeacherProfile
    extra = 0


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (('University', {'fields': ('role', 'approval_status', 'phone')}),)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('University', {'fields': ('role', 'approval_status', 'first_name', 'last_name', 'email', 'phone')}),)
    list_display = ('username', 'first_name', 'last_name', 'role', 'approval_status')
    list_filter = ('role', 'approval_status')
    search_fields = ('username', 'first_name', 'last_name', 'email')
    inlines = [StudentProfileInline, TeacherProfileInline]


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'department', 'total_semesters')


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('roll_no', 'user', 'program', 'semester_no')
    list_filter = ('program', 'semester_no')
    search_fields = ('roll_no', 'user__username', 'user__first_name')


@admin.register(Offering)
class OfferingAdmin(admin.ModelAdmin):
    list_display = ('subject', 'program', 'semester_no', 'section', 'teacher', 'term', 'student_count')
    list_filter = ('term', 'program', 'teacher')
    search_fields = ('subject__code', 'subject__title')
    actions = ['enroll_matching_students']

    @admin.display(description='Students')
    def student_count(self, obj):
        return obj.enrollments.count()

    @admin.action(description='Enrol ALL students of this program + semester')
    def enroll_matching_students(self, request, queryset):
        for off in queryset:
            students = StudentProfile.objects.filter(program=off.program, semester_no=off.semester_no,
                                                     user__approval_status='approved')
            n = 0
            for sp in students:
                _, created = Enrollment.objects.get_or_create(student=sp.user, offering=off)
                n += created
            self.message_user(request, f'{off}: {n} new students enrolled ({students.count()} match).',
                              messages.SUCCESS)


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    inlines = [QuestionInline]


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'offering')
    list_filter = ('offering__term', 'offering__program')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'offering', 'author', 'created_at')


admin.site.register([Department, Term, Subject, Assignment, Submission, QuizAttempt,
                     AttendanceSession, AttendanceRecord])
