from django.urls import path

from .views import batch_allocation

app_name = "orders"

urlpatterns = [
    path("batch-allocation/", batch_allocation, name="batch_allocation"),
]
