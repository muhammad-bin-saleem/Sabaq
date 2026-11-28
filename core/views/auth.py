from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from ..decorators import role_of
from ..forms import SignupForm


class PortalLoginView(LoginView):
    template_name = 'auth/login.html'
    authentication_form = None

    def get_form_class(self):
        from ..forms import LoginForm
        return LoginForm


def home(request):
    """One door, three portals: send each person to their own."""
    if not request.user.is_authenticated:
        return redirect('login')
    return redirect({'admin': 'admin_home', 'teacher': 'teacher_home',
                     'student': 'student_home'}[role_of(request.user)])


def signup(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = SignupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        if user.approval_status == 'approved':
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            return redirect('home')
        request.session['signup_role'] = user.role
        return redirect('signup_done')
    return render(request, 'auth/signup.html', {'form': form})


def signup_done(request):
    return render(request, 'auth/signup_done.html', {'role': request.session.pop('signup_role', 'student')})
