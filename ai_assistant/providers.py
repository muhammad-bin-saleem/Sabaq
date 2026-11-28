"""
The ONLY file that talks to an AI company. To use another provider (OpenAI, Claude...),
add a function here and register it in PROVIDERS. Nothing else in the project changes.
"""
import time

import requests
from django.conf import settings


class AIError(Exception):
    """Raised with a message that is safe to show to the user."""


def _gemini(system, messages, json_mode, temperature):
    if not settings.AI_API_KEY:
        raise AIError('The AI is not configured yet. Ask the admin to add the API key.')
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{settings.AI_MODEL}:generateContent'
    body = {
        'system_instruction': {'parts': [{'text': system}]},
        'contents': [{'role': 'model' if m['role'] == 'assistant' else 'user',
                      'parts': [{'text': m['text']}]} for m in messages],
        'generationConfig': {'temperature': temperature},
    }
    if json_mode:
        body['generationConfig']['responseMimeType'] = 'application/json'
    headers = {'x-goog-api-key': settings.AI_API_KEY}
    r = None
    for attempt in range(2):                       # one retry for busy/limited servers
        try:
            r = requests.post(url, json=body, headers=headers, timeout=45)
        except requests.RequestException:
            raise AIError('Cannot reach the AI service. Check your internet connection.')
        if r.status_code in (429, 503) and attempt == 0:
            time.sleep(2)
            continue
        break
    if r.status_code == 429:
        raise AIError('The AI is busy right now (free limit reached). Please try again in a minute.')
    if r.status_code in (400, 403) and 'API key' in r.text:
        raise AIError('The AI API key is not valid. Ask the admin to check it.')
    if r.status_code != 200:
        raise AIError(f'The AI service returned an error ({r.status_code}).')
    try:
        return r.json()['candidates'][0]['content']['parts'][0]['text']
    except (KeyError, IndexError, ValueError):
        raise AIError('The AI gave an unexpected answer. Please try again.')


PROVIDERS = {'gemini': _gemini}


def generate(system, messages, json_mode=False, temperature=0.4):
    """messages = [{'role': 'user'|'assistant', 'text': '...'}]. Returns the reply text."""
    fn = PROVIDERS.get(settings.AI_PROVIDER)
    if not fn:
        raise AIError(f'Unknown AI provider "{settings.AI_PROVIDER}".')
    return fn(system, messages, json_mode, temperature)
