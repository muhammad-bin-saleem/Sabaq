import json
from datetime import date
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_POST

from .. import services

__all__ = ['sync_api', 'service_worker', 'manifest']


@require_POST
def sync_api(request):
    """Receives things done offline (quiz attempts, submissions, attendance) and saves them."""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'login required'}, status=401)
    try:
        items = json.loads(request.body)['items']
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'bad payload'}, status=400)
    done, failed = [], []
    for item in items:
        cid = str(item.get('client_id', ''))[:64]
        try:
            with transaction.atomic():
                t = item['type']
                if t == 'submission':
                    services.save_submission(request.user, int(item['assignment_id']), str(item['text']), cid)
                elif t == 'quiz':
                    answers = {str(k): int(v) for k, v in item['answers'].items()}
                    services.save_quiz_attempt(request.user, int(item['quiz_id']), answers, cid)
                elif t == 'attendance':
                    marks = {str(k): bool(v) for k, v in item['marks'].items()}
                    services.save_attendance(request.user, int(item['offering_id']),
                                             date.fromisoformat(item['date']), marks)
                else:
                    raise ValueError('unknown type')
            done.append(cid)
        except Exception:
            failed.append(cid)
    return JsonResponse({'synced': done, 'failed': failed})


def service_worker(request):
    js = (Path(settings.BASE_DIR) / 'core' / 'static' / 'js' / 'sw.js').read_text()
    resp = HttpResponse(js, content_type='application/javascript')
    resp['Service-Worker-Allowed'] = '/'
    resp['Cache-Control'] = 'no-cache'
    return resp


def manifest(request):
    data = {'name': settings.SITE_NAME, 'short_name': settings.SITE_NAME[:12], 'start_url': '/', 'scope': '/',
            'display': 'standalone', 'background_color': '#ffffff', 'theme_color': '#4f46e5',
            'icons': [{'src': '/static/icons/icon-192.png', 'sizes': '192x192', 'type': 'image/png'},
                      {'src': '/static/icons/icon-512.png', 'sizes': '512x512', 'type': 'image/png'}]}
    return HttpResponse(json.dumps(data), content_type='application/manifest+json')
