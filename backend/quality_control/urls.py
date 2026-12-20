from django.urls import path

from .views import ncr_list

app_name = "quality_control"

urlpatterns = [
    path("ncr/", ncr_list, name="ncr_list"),
]
