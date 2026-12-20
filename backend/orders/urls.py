from django.urls import path

from .views import batch_allocation, shipment_loading, shipment_note

app_name = "orders"

urlpatterns = [
    path("batch-allocation/", batch_allocation, name="batch_allocation"),
    path("loading/", shipment_loading, name="shipment_loading"),
    path("shipments/<int:shipment_id>/note/", shipment_note, name="shipment_note"),
]
