from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ADMIN, TEACHER, STUDENT = 'admin', 'teacher', 'student'
    ROLE_CHOICES = [(ADMIN, 'Admin'), (TEACHER, 'Teacher'), (STUDENT, 'Student')]
    PENDING, APPROVED, REJECTED = 'pending', 'approved', 'rejected'
    APPROVAL_CHOICES = [(PENDING, 'Pending'), (APPROVED, 'Approved'), (REJECTED, 'Rejected')]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=STUDENT)
    approval_status = models.CharField(max_length=10, choices=APPROVAL_CHOICES, default=APPROVED)
    phone = models.CharField(max_length=20, blank=True)

    @property
    def is_admin_role(self):
        return self.is_superuser or self.role == self.ADMIN

    @property
    def is_teacher(self):
        return self.role == self.TEACHER and not self.is_superuser

    @property
    def is_student(self):
        return self.role == self.STUDENT and not self.is_superuser

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        parts = self.display_name.split()
        return (parts[0][0] + (parts[1][0] if len(parts) > 1 else '')).upper()

    def __str__(self):
        return f'{self.display_name} ({self.role})'
