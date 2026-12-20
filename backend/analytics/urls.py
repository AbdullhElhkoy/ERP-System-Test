from django.urls import path
from analytics import dept_views, views

app_name = "analytics"

urlpatterns = [
    path("", views.analytics_dashboard, name="dashboard"),
    path("production/", views.production_analytics, name="production"),
    path("stock/", views.stock_analytics, name="stock"),
    path("stock-issues/", views.stock_issue_analysis, name="stock_issues"),
    path("spc/", views.spc_analytics, name="spc"),
    path("quality/", views.quality_analytics, name="quality"),
    # JSON API for AJAX charts
    path("api/production-chart/", views.api_production_chart, name="api_production_chart"),
    path("api/stock-snapshot/", views.api_stock_snapshot, name="api_stock_snapshot"),
    path("api/spc-data/", views.api_spc_data, name="api_spc_data"),
    # لوحات الإدارات ومقارنة المصانع
    path("departments/", dept_views.department_hub, name="departments"),
    path("departments/<slug:code>/", dept_views.department_dashboard, name="department"),
    path("plants/", dept_views.cross_plant, name="cross_plant"),
]
