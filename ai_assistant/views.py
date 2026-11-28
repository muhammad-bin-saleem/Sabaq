import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from core.models import LessonPage, Offering
from core.services import can_view_offering

from . import docs, services
from .models import ChatDocument, ChatMessage
from .providers import AIError


def _scope(request, offering_id, lesson_id):
    """Find what the chat is about, and make sure the user is allowed to see it."""
    lesson = offering = None
    if lesson_id:
        lesson = LessonPage.objects.filter(pk=lesson_id).first()
        if lesson:
            offering = lesson.offering
    elif offering_id:
        offering = Offering.objects.filter(pk=offering_id).first()
    if offering is not None and not can_view_offering(request.user, offering):
        return None, None, False
    return offering, lesson, True


@login_required
@require_POST
def chat_api(request):
    try:
        data = json.loads(request.body)
        message = str(data['message']).strip()[:1500]
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'Bad request.'}, status=400)
    if not message:
        return JsonResponse({'error': 'Type a message first.'}, status=400)
    offering, lesson, ok = _scope(request, data.get('offering_id'), data.get('lesson_id'))
    if not ok:
        return JsonResponse({'error': 'You cannot chat about this course.'}, status=403)
    mode = 'teacher' if request.user.is_teacher else 'student'
    try:
        reply = services.chat_reply(request.user, message, mode, offering, lesson)
    except AIError as e:
        return JsonResponse({'error': str(e)}, status=503)
    return JsonResponse({'reply': reply, 'left': services.chats_left(request.user)})


@login_required
@require_GET
def chat_history(request):
    offering, lesson, ok = _scope(request, request.GET.get('offering_id'), request.GET.get('lesson_id'))
    if not ok:
        return JsonResponse({'messages': []})
    mode = 'teacher' if request.user.is_teacher else 'student'
    qs = ChatMessage.objects.filter(user=request.user, mode=mode, offering=offering, lesson=lesson).order_by('-id')[:20]
    doc = services.latest_document(request.user, mode, offering, lesson)
    return JsonResponse({'messages': [{'role': m.role, 'text': m.text} for m in list(qs)[::-1]],
                         'document': doc.name if doc else None})


@login_required
@require_POST
def upload_api(request):
    """Attach a document to the chat. Only its text is kept, and only for this user and this chat."""
    f = request.FILES.get('file')
    if f is None:
        return JsonResponse({'error': 'Choose a file first.'}, status=400)
    offering, lesson, ok = _scope(request, request.POST.get('offering_id'), request.POST.get('lesson_id'))
    if not ok:
        return JsonResponse({'error': 'You cannot chat about this course.'}, status=403)
    mode = 'teacher' if request.user.is_teacher else 'student'
    try:
        name, text = docs.extract_text(f)
    except AIError as e:
        return JsonResponse({'error': str(e)}, status=400)
    ChatDocument.objects.filter(user=request.user, mode=mode, offering=offering, lesson=lesson).delete()
    ChatDocument.objects.create(user=request.user, mode=mode, offering=offering, lesson=lesson, name=name, text=text)
    return JsonResponse({'name': name, 'chars': len(text)})


@login_required
@require_POST
def clear_document(request):
    try:
        data = json.loads(request.body or '{}')
    except ValueError:
        data = {}
    offering, lesson, ok = _scope(request, data.get('offering_id'), data.get('lesson_id'))
    if not ok:
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    mode = 'teacher' if request.user.is_teacher else 'student'
    ChatDocument.objects.filter(user=request.user, mode=mode, offering=offering, lesson=lesson).delete()
    return JsonResponse({'ok': True})