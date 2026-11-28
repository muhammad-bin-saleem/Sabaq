from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User

from .models import Offering


@receiver(post_save, sender=Offering)
def offering_saved(sender, instance, **kwargs):
    from .cms import sync_teacher_access
    sync_teacher_access(instance)


@receiver(post_save, sender=User)
def user_saved(sender, instance, **kwargs):
    if instance.role == User.TEACHER and instance.approval_status == User.APPROVED and instance.pk:
        from .cms import grant_teacher_base_access
        grant_teacher_base_access(instance)
