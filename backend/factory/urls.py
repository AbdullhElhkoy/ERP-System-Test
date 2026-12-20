from django.urls import path

from .views import process_reading_grid, final_product_entry_grid
from .quality_batch_views import quality_batch_coa, quality_batches
from .report_views import production_report
from .sampling_views import sampling_rules
from .production_views import (
    production_hub, plant_receipt, reaction_entry, product_entry, packing_entry, production_data,
    production_lot,
)

app_name = "factory"

urlpatterns = [
    path("production/", production_hub, name="production_hub"),
    path("production/receipt/", plant_receipt, name="plant_receipt"),
    path("production/reaction/", reaction_entry, name="reaction_entry"),
    path("production/product/", product_entry, name="product_entry"),
    path("production/packing/", packing_entry, name="packing_entry"),
    path("production/data/", production_data, name="production_data"),
    path("lots/<int:batch_id>/", production_lot, name="production_lot"),
    path("quality-batches/", quality_batches, name="quality_batches"),
    path("sampling-rules/", sampling_rules, name="sampling_rules"),
    path("reports/", production_report, name="production_report"),
    path("quality-batches/<int:batch_id>/coa/", quality_batch_coa, name="quality_batch_coa"),
    path("process-reading/", process_reading_grid, name="process_reading_grid"),
    path(
        "final-product/<int:plant_id>/<slug:packing_slug>/",
        final_product_entry_grid,
        name="final_product_entry_grid",
    ),
]
