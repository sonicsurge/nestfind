from django.urls import path

from apps.scouts.chat_views import BriefChatFileView, BriefChatView

urlpatterns = [
    path(
        "<uuid:brief_id>/chat/",
        BriefChatView.as_view(),
        name="brief-chat",
    ),
    path(
        "<uuid:brief_id>/chat/files/<uuid:message_id>/",
        BriefChatFileView.as_view(),
        name="brief-chat-file",
    ),
]
