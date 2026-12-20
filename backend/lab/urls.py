from django.urls import path

from .sampling_views import lab_sampling, sample_sheet

app_name = "lab"

urlpatterns = [
    path("sampling/", lab_sampling, name="lab_sampling"),
    path("samples/<int:sample_id>/", sample_sheet, name="sample_sheet"),
]
