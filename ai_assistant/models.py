from django.conf import settings
from django.db import models


class ChatMessage(models.Model):
    """Stored chat history so a conversation survives a page reload."""
    USER, ASSISTANT = 'user', 'assistant'
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chat_messages')
    mode = models.CharField(max_length=10, default='student')           # student / teacher
    offering = models.ForeignKey('core.Offering', null=True, blank=True, on_delete=models.CASCADE)
    lesson = models.ForeignKey('core.LessonPage', null=True, blank=True, on_delete=models.CASCADE)
    role = models.CharField(max_length=10)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']




class ChatDocument(models.Model):
    """A document the user attached to the chat. Only the extracted text is kept (not the file)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chat_documents')
    mode = models.CharField(max_length=10, default='student')
    offering = models.ForeignKey('core.Offering', null=True, blank=True, on_delete=models.CASCADE)
    lesson = models.ForeignKey('core.LessonPage', null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=200)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        