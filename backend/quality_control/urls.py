from django.urls import path

from .report_views import quality_report
from .views import ncr_list, quality_decisions, quality_decision

app_name = "quality_control"

urlpatterns = [
    path("ncr/", ncr_list, name="ncr_list"),
    path("reports/", quality_report, name="quality_report"),
    path("decisions/", quality_decisions, name="quality_decisions"),
    path("decisions/<int:sample_id>/", quality_decision, name="quality_decision"),
]
