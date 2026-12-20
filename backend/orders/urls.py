from django.urls import path

from .report_views import shipping_report

from .views import (
    batch_allocation, shipment_loading, shipment_note,
    shipment_preparation, shipment_documents, shipment_packing_list,
    sales_orders, export_orders,
)

app_name = "orders"

urlpatterns = [
    path("batch-allocation/", batch_allocation, name="batch_allocation"),
    path("sales/", sales_orders, name="sales_orders"),
    path("export/", export_orders, name="export_orders"),
    path("loading/", shipment_loading, name="shipment_loading"),
    path("shipments/<int:shipment_id>/note/", shipment_note, name="shipment_note"),
    path("preparation/", shipment_preparation, name="shipment_preparation"),
    path("documents/", shipment_documents, name="shipment_documents"),
    path("reports/", shipping_report, name="shipping_report"),
    path("shipments/<int:shipment_id>/packing-list/", shipment_packing_list, name="shipment_packing_list"),
]
