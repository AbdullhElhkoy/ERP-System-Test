from django.urls import path

from .views import photo_gallery

app_name = "core"

urlpatterns = [
    path("photos/", photo_gallery, name="photo_gallery"),
]
