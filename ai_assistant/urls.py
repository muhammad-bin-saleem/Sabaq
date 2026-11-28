from django.urls import path

from . import views

urlpatterns = [
    path('chat/', views.chat_api, name='ai_chat'),
    path('chat/history/', views.chat_history, name='ai_history'),
    path('chat/upload/', views.upload_api, name='ai_upload'),
    path('chat/document/clear/', views.clear_document, name='ai_doc_clear'),
]