"""الإنتاج: المصنع يستلم الخام المصروف له، يسجّل التفاعل، ثم المنتج النهائي، ثم التعبئة."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from plants.models import Plant


class ProductionBatch(models.Model):
    STATUS_RECEIVED = "received"
    STATUS_REACTED = "reacted"
    STATUS_PRODUCED = "produced"
    STATUS_PACKED = "packed"
    STATUS_CHOICES = [
        (STATUS_RECEIVED, "استلم المصنع الخام"),
        (STATUS_REACTED, "اتسجل التفاعل"),
        (STATUS_PRODUCED, "اتسجل المنتج النهائي"),
        (STATUS_PACKED, "اتعبأ"),
    ]

    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="production_batches")
    material = models.ForeignKey(
        "raw_materials.Material", on_delete=models.PROTECT, related_name="production_batches"
    )
    issue = models.ForeignKey(
        "raw_materials.InventoryTransaction", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="production_batches",
        help_text="حركة الصرف التي جاءت منها الشحنة",
    )
    quantity_tons = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    received_at = models.DateTimeField()
    received_by = models.CharField(max_length=100, blank=True)
    shift = models.ForeignKey(
        "employees.ShiftType", on_delete=models.SET_NULL, null=True, blank=True,
        db_column="shift_id", related_name="production_batches",
        help_text="الوردية التي استلمت الخام وفتحت اللوط — أساس تتبع اللوط في تقارير الوردية",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RECEIVED)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "factory_production_batches"
        ordering = ["-received_at"]
        permissions = [
            ("plant_receipt", "Can receive issued material at the plant"),
            ("record_reaction", "Can record reaction readings"),
            ("record_product", "Can record the finished product"),
            ("record_packing", "Can record the packing step"),
        ]

    def __str__(self):
        return f"{self.plant} — {self.material} — {self.received_at:%Y-%m-%d}"


class PackingRecord(models.Model):
    batch = models.ForeignKey(ProductionBatch, on_delete=models.CASCADE, related_name="packing_records")
    ton = models.ForeignKey(
        "factory.Ton", on_delete=models.SET_NULL, null=True, blank=True, related_name="packing_records"
    )
    packing_type = models.ForeignKey(
        "factory.PackingType", on_delete=models.PROTECT, null=True, blank=True, related_name="production_packing_records"
    )
    packing_location = models.ForeignKey(
        "factory.PackingLocation", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="production_packing_records",
    )
    bags = models.PositiveIntegerField(null=True, blank=True)
    weight_tons = models.DecimalField(max_digits=10, decimal_places=3, default=0)
    packed_at = models.DateTimeField()
    packed_by = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "factory_packing_records"
        ordering = ["-packed_at"]

    def __str__(self):
        return f"{self.batch} — {self.weight_tons} طن"
