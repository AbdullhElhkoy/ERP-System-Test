from django.urls import path

from .sampling_views import lab_sampling

app_name = "lab"

urlpatterns = [
    path("sampling/", lab_sampling, name="lab_sampling"),
]
