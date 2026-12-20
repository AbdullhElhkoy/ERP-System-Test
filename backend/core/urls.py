from django.urls import path

from .views import all_screens, notifications_page, photo_gallery, section_screens, work_messages

app_name = "core"

urlpatterns = [
    path("photos/", photo_gallery, name="photo_gallery"),
    path("messages/", work_messages, name="work_messages"),
    path("notifications/", notifications_page, name="notifications"),
    path("screens/", all_screens, name="all_screens"),
    path("screens/<slug:key>/", section_screens, name="section"),
]
