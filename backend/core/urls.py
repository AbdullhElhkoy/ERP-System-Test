from django.urls import path

from .views import notifications_page, photo_gallery, work_messages

app_name = "core"

urlpatterns = [
    path("photos/", photo_gallery, name="photo_gallery"),
    path("messages/", work_messages, name="work_messages"),
    path("notifications/", notifications_page, name="notifications"),
]
