from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render

from ..forms import ProfileForm
from ..models import Announcement


@login_required
def announcements(request):
    u = request.user
    if u.is_admin_role:
        q = Q()
    elif u.is_teacher:
        q = Q(offering__teacher=u) | Q(offering__isnull=True)
    else:
        q = Q(offering__enrollments__student=u) | Q(offering__isnull=True)
    items = Announcement.objects.filter(q).distinct().select_related('offering__subject', 'author')
    return render(request, 'shared/announcements.html', {'items': items})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Profile updated.')
        return redirect('profile')
    return render(request, 'shared/profile.html', {'form': form})


def offline_page(request):
    return render(request, 'shared/offline.html')
