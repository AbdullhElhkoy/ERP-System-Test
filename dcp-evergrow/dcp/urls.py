from django.urls import path

from dcp import views

app_name = "dcp"

urlpatterns = [
    path("login/", views.dcp_login, name="login"),
    path("logout/", views.dcp_logout, name="logout"),
    path("", views.home, name="home"),
    path("theme/", views.set_theme, name="set_theme"),
    path("reports/", views.report_list, name="reports"),
    path("reports/new/", views.report_new, name="report_new"),
    path("reports/current/", views.report_current, name="report_current"),
    path("reports/<int:report_id>/", views.report_detail, name="report_detail"),
    path("limits/", views.limits, name="limits"),
    path("spec/", views.spec, name="spec"),
    path("spec/bags/", views.spec_bags, name="spec_bags"),
    path("spec/sheet.png", views.spec_sheet, name="spec_sheet"),
    path("reasons/", views.reasons, name="reasons"),
    path("entry/", views.entries_page, name="entries"),
    path("entry/loading/", views.loading_entry, name="loading"),
    path("entry/preparation/", views.preparation_entry, name="preparation"),
    path("entry/production/", views.production_grid, name="production"),
    path("entry/production/classify/", views.production_classify, name="production_classify"),
    path("entry/production/classify.xlsx", views.classify_xlsx, name="classify_xlsx"),
    path("entry/delivery/", views.delivery_hub, name="delivery"),
    path("entry/delivery/bags/", views.delivery_bags_entry, name="delivery_bags"),
    path("entry/delivery/bags/edit/", views.delivery_bags_edit, name="delivery_bags_edit"),
    path("entry/delivery/bags/done/", views.delivery_bags_done, name="delivery_bags_done"),
    path("entry/delivery/sacks/", views.delivery_sacks_entry, name="delivery_sacks"),
    path("entry/delivery/sacks/edit/", views.delivery_sacks_edit, name="delivery_sacks_edit"),
    path("entry/delivery/sacks/done/", views.delivery_sacks_done, name="delivery_sacks_done"),
    path("entry/sacks/", views.sacks_entry, name="sacks"),
    path("spec/packing/", views.packing_spec, name="packing_spec"),
    path("packing/classify/", views.packing_classify, name="packing_classify"),
    path("packing/shift/", views.packing_shift, name="packing_shift"),
    path("entry/return-store/", views.entry_screen, {"slug": "return_store"}, name="return_store"),
    path("entry/return-customers/", views.entry_screen, {"slug": "return_customers"}, name="return_customers"),
    path("lists/", views.lists_view, name="lists"),
    path("sales-orders/", views.sales_orders, name="sales_orders"),
    path("entry/<slug:slug>/", views.entry_screen, name="entry"),
    path("listing/", views.listing_view, name="listing"),
    path("listing/export.xlsx", views.listing_xlsx, name="listing_xlsx"),
    path("listing/print/", views.listing_print, name="listing_print"),
    # بيانات الاختبار متشالة من التطبيق مؤقتاً — الكود موجود في views.test_data
    # وفي testdata.py. ترجيعها = سطر واحد هنا + الكارت في الرئيسية.
    # path("test-data/", views.test_data, name="test_data"),
    path("analysis/", views.analysis, name="analysis"),
    path("analysis/export.xlsx", views.analysis_xlsx, name="analysis_xlsx"),
    path("analysis/print/", views.analysis_print, name="analysis_print"),
]
