from django.urls import path

from dcp import views

app_name = "dcp"

urlpatterns = [
    path("login/", views.dcp_login, name="login"),
    path("logout/", views.dcp_logout, name="logout"),
    path("", views.home, name="home"),
    path("reports/", views.report_list, name="reports"),
    path("reports/new/", views.report_new, name="report_new"),
    path("reports/<int:report_id>/", views.report_detail, name="report_detail"),
    path("limits/", views.limits, name="limits"),
    path("reasons/", views.reasons, name="reasons"),
    path("test-data/", views.test_data, name="test_data"),
    path("analysis/", views.analysis, name="analysis"),
    path("analysis/export.xlsx", views.analysis_xlsx, name="analysis_xlsx"),
    path("analysis/print/", views.analysis_print, name="analysis_print"),
]
