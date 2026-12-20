"""باتش الجودة: اللوط بعد اعتماد الجودة، وهو اللي بيتخصّص للطلبيات.

اللوط (ProductionBatch) هو الإنتاج. الباتش هو نفس اللوط بعد ما الجودة تعتمده،
وبعد كده هو اللي يتخصّص لطلبية بعينها — ومينفعش يتباع لطلبية تانية.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models

from plants.models import Plant


class QualityBatch(models.Model):
    STATUS_APPROVED = "approved"
    STATUS_HOLD = "hold"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_APPROVED, "معتمد"),
        (STATUS_HOLD, "موقوف"),
        (STATUS_REJECTED, "مرفوض"),
    ]

    batch_code = models.CharField(max_length=30, unique=True)
    production_batch = models.OneToOneField(
        "factory.ProductionBatch", on_delete=models.PROTECT, related_name="quality_batch",
        help_text="اللوط اللي اتعمل منه الباتش",
    )
    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="quality_batches")
    product = models.ForeignKey(
        "finished_products.Product", on_delete=models.PROTECT, null=True, blank=True,
        related_name="quality_batches",
    )
    grade = models.ForeignKey(
        "factory.Grade", on_delete=models.PROTECT, null=True, blank=True, related_name="quality_batches",
    )
    packing_type = models.ForeignKey(
        "factory.PackingType", on_delete=models.PROTECT, null=True, blank=True,
        related_name="quality_batches",
    )
    quantity_tons = models.DecimalField(max_digits=12, decimal_places=3)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_APPROVED)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="approved_quality_batches",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "factory_quality_batches"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.batch_code} — {self.plant} — {self.quantity_tons}"

    @property
    def allocated_tons(self):
        total = self.order_allocations.aggregate(s=models.Sum("quantity"))["s"]
        return total or Decimal("0")

    @property
    def available_tons(self):
        return self.quantity_tons - self.allocated_tons

    @property
    def is_allocated(self):
        return self.order_allocations.exists()

    def delete(self, *args, **kwargs):
        """باتش اتخصّص لطلبية مينفعش يتشال — السجل التاريخي محفوظ."""
        if self.is_allocated:
            raise ValueError("باتش متخصّص لطلبية — مينفعش يتحذف")
        return super().delete(*args, **kwargs)
