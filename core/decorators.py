from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_of(user):
    return 'admin' if user.is_admin_role else user.role


def role_required(*roles):
    """Lets only the listed roles ('student', 'teacher', 'admin') into a page."""
    def deco(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if role_of(request.user) not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return deco
