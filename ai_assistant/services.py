"""What the AI is used for: lesson summary + quiz, and a context-aware chatbot."""
import json
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.html import strip_tags

from .models import ChatDocument, ChatMessage
from .providers import AIError, generate


# ---------- reading a Wagtail lesson as plain text ----------
def lesson_text(page, limit=12000):
    parts = [page.title, page.intro or '']
    for block in page.body:
        t, v = block.block_type, block.value
        if t in ('heading',):
            parts.append(f'\n## {v}')
        elif t == 'text':
            parts.append(strip_tags(str(v)))
        elif t == 'callout':
            parts.append(strip_tags(str(v['text'])))
        elif t == 'code':
            parts.append(f"Code ({v.get('language') or ''}):\n{v['code']}")
        elif t == 'video' and v.get('title'):
            parts.append(f'[Video: {v["title"]}]')
        elif t == 'slides':
            parts.append(f'[Slides: {v["title"]}]')
    return '\n'.join(p for p in parts if p).strip()[:limit]


# ---------- summary + quiz ----------
PACK_PROMPT = """You are a teaching assistant. Read the lesson and return ONLY valid JSON:
{"summary": "3-5 sentence summary for students",
 "questions": [{"text": "...", "options": ["A","B","C","D"], "correct": 0}]}
Rules: exactly 5 multiple-choice questions, exactly 4 options each, "correct" is the 0-based
index of the right option, and every question must be answerable from the lesson text only."""


def parse_pack(raw):
    raw = raw.strip()
    if raw.startswith('```'):
        raw = raw.strip('`')
        raw = raw[raw.find('{'):]
    try:
        data = json.loads(raw)
    except ValueError:
        raise AIError('The AI did not return a valid result. Please try again.')
    summary = str(data.get('summary', '')).strip()
    questions = []
    for q in data.get('questions', []):
        opts, correct = q.get('options'), q.get('correct')
        if q.get('text') and isinstance(opts, list) and len(opts) == 4 \
                and isinstance(correct, int) and 0 <= correct <= 3:
            questions.append({'text': str(q['text']), 'options': [str(o) for o in opts], 'correct': correct})
    if not summary or not questions:
        raise AIError('The AI result was incomplete. Please try again.')
    return {'summary': summary, 'questions': questions}


def generate_lesson_pack(page):
    text = lesson_text(page)
    if len(text) < 80:
        raise AIError('This lesson has too little text. Add some content first.')
    raw = generate(PACK_PROMPT, [{'role': 'user', 'text': f'LESSON:\n{text}'}], json_mode=True, temperature=0.3)
    return parse_pack(raw)


# ---------- chatbot ----------
STUDENT_SYSTEM = """You are a friendly study assistant inside a university learning platform.
Help the student understand their course material. Be clear and concise, use simple words and
short examples. If the question is unrelated to studying, politely steer back to the course.
Do not write complete answers to graded assignments; guide the student with hints instead.
{context}"""

TEACHER_SYSTEM = """You are an assistant for a university teacher. Help with lesson planning,
explanations, quiz ideas, assignment descriptions and feedback wording. Be concise and practical.
{context}"""

def latest_document(user, mode, offering, lesson):
    return ChatDocument.objects.filter(user=user, mode=mode, offering=offering, lesson=lesson).order_by('-id').first()


def document_context(doc):
    if doc is None:
        return ''
    return (f'\nThe user attached a document named "{doc.name}". Use it to answer questions about it '
            f'(summaries, explanations, quiz questions). If the answer is not in the document, say so.\n'
            f'--- DOCUMENT START ---\n{doc.text}\n--- DOCUMENT END ---')

def build_context(offering, lesson):
    if lesson is not None:
        return f'\nThe student is currently reading this lesson. Base your answers on it:\n---\n{lesson_text(lesson, 8000)}\n---'
    if offering is not None:
        titles = [l.title for l in offering.cms_page.get_children().live()] if hasattr(offering, 'cms_page') else []
        return (f'\nThe course is "{offering.label}". Lessons so far: ' + (', '.join(titles) or 'none yet') + '.')
    return ''


def chats_left(user):
    since = timezone.now() - timedelta(hours=1)
    used = ChatMessage.objects.filter(user=user, role=ChatMessage.USER, created_at__gte=since).count()
    return max(0, settings.AI_CHATS_PER_HOUR - used)


def chat_reply(user, message, mode, offering=None, lesson=None):
    if chats_left(user) <= 0:
        raise AIError('You have reached the hourly chat limit. Please try again later.')
    context = build_context(offering, lesson) + document_context(latest_document(user, mode, offering, lesson))
    system = (TEACHER_SYSTEM if mode == 'teacher' else STUDENT_SYSTEM).format(context=context)
    history = list(ChatMessage.objects.filter(user=user, mode=mode, offering=offering, lesson=lesson)
                   .order_by('-id')[:8])[::-1]
    msgs = [{'role': h.role, 'text': h.text} for h in history] + [{'role': 'user', 'text': message}]
    reply = generate(system, msgs, temperature=0.5)
    ChatMessage.objects.create(user=user, mode=mode, offering=offering, lesson=lesson,
                               role=ChatMessage.USER, text=message)
    ChatMessage.objects.create(user=user, mode=mode, offering=offering, lesson=lesson,
                               role=ChatMessage.ASSISTANT, text=reply)
    return reply
