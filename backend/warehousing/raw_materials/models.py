from decimal import Decimal
from django.conf import settings
from django.db import models, transaction
from django.db.models import Sum, Case, When, DecimalField

from plants.tenancy import CompanyScopedManager


class Material(models.Model):
    material_code = models.CharField(max_length=20, unique=True)
    material_name = models.CharField(max_length=100)
    description   = models.TextField(blank=True)
    is_active     = models.BooleanField(default=True)

    class Meta:
        db_table = "materials"
        ordering = ["material_name"]

    def __str__(self):
        return self.material_name


class Supplier(models.Model):
    supplier_code = models.CharField(max_length=20, unique=True)
    supplier_name = models.CharField(max_length=150)
    phone         = models.CharField(max_length=30, blank=True)
    email         = models.EmailField(blank=True)
    address       = models.TextField(blank=True)
    is_active     = models.BooleanField(default=True)

    class Meta:
        db_table = "suppliers"
        ordering = ["supplier_name"]

    def __str__(self):
        return self.supplier_name


class MaterialForm(models.Model):
    """أشكال الخامة كما يستلمها المخزن: مطحون، مجروش، وأي شكل آخر للخامة دي."""

    material  = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="forms")
    name      = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "material_forms"
        ordering = ["material__material_name", "name"]
        unique_together = [("material", "name")]

    def __str__(self):
        return f"{self.material.material_name} — {self.name}"


class PackingType(models.Model):
    """أنواع التعبئة كما يكتبها المخزن: بجزات، سايب، وأي نوع آخر."""

    name      = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "packing_types"
        ordering = ["name"]

    def __str__(self):
        return self.name


class MaterialTest(models.Model):
    material  = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="tests")
    test_code = models.CharField(max_length=30, unique=True)
    test_name = models.CharField(max_length=100)
    unit      = models.CharField(max_length=20)

    class Meta:
        db_table = "material_tests"
        ordering  = ["material", "test_name"]

    def __str__(self):
        return f"{self.material.material_name} - {self.test_name}"


class MaterialSpecification(models.Model):
    material          = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="specifications")
    test              = models.ForeignKey(MaterialTest, on_delete=models.CASCADE, related_name="specifications")
    specification_min = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    specification_max = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    is_active         = models.BooleanField(default=True)
    notes             = models.TextField(blank=True)

    class Meta:
        db_table      = "material_specifications"
        unique_together = (("material", "test"),)
        ordering      = ["material", "test"]

    def __str__(self):
        return f"{self.material} - {self.test}"


class MaterialStorage(models.Model):
    """A raw-material storage belongs to the warehouse, not to a plant.

    More than one plant can work with the same material, so stock is held at
    warehouse level; only issuing a material names a plant.
    """
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="storages")
    company = models.ForeignKey(
        "plants.Company", on_delete=models.PROTECT, null=True, blank=True,
        related_name="storages", help_text="الشركة التي يتبعها المخزن",
    )
    storage_code = models.CharField(max_length=30, unique=True)
    storage_name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    allow_estimated_issue = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    # المخزن تابع للشركة زي المصنع: الشاشات بتشوف مخازن الشركة الحالية بس.
    objects = CompanyScopedManager()
    all_companies = models.Manager()

    class Meta:
        db_table = "material_storages"
        ordering = ["material", "storage_name"]
        unique_together = (("material", "storage_name"),)

    @property
    def current_balance(self):
        totals = self.transactions.aggregate(
            incoming=Sum(
                Case(When(movement_type=InventoryTransaction.MOVEMENT_IN, then="quantity_tons"),
                     default=Decimal("0"), output_field=DecimalField())
            ),
            outgoing=Sum(
                Case(When(movement_type=InventoryTransaction.MOVEMENT_OUT, then="quantity_tons"),
                     default=Decimal("0"), output_field=DecimalField())
            ),
            adjustments=Sum(
                Case(When(movement_type=InventoryTransaction.MOVEMENT_ADJUSTMENT, then="quantity_tons"),
                     default=Decimal("0"), output_field=DecimalField())
            ),
        )
        return (
            (totals["incoming"] or Decimal("0"))
            - (totals["outgoing"] or Decimal("0"))
            + (totals["adjustments"] or Decimal("0"))
        )

    def __str__(self):
        return f"{self.material.material_name} - {self.storage_name}"


class RawMaterialDelivery(models.Model):
    DECISION_ACCEPTED              = "accepted"
    DECISION_REJECTED              = "rejected"
    DECISION_ACCEPTED_WITH_DEDUCTION = "accepted_with_deduction"

    STATUS_ARRIVED = "arrived"
    STATUS_WRITTEN = "written"
    STATUS_SAMPLED = "sampled"
    STATUS_DECIDED = "decided"
    STATUS_WEIGHED = "weighed"
    STATUS_CHOICES = [
        (STATUS_ARRIVED, "وصلت"),
        (STATUS_WRITTEN, "كتبها المخزن"),
        (STATUS_SAMPLED, "اتعملها عينة"),
        (STATUS_DECIDED, "اتقرر"),
        (STATUS_WEIGHED, "اتوزنت"),
    ]

    DECISION_CHOICES = [
        (DECISION_ACCEPTED,               "مقبولة"),
        (DECISION_REJECTED,               "مرفوضة"),
        (DECISION_ACCEPTED_WITH_DEDUCTION, "مقبولة بخصم"),
    ]

    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="deliveries")
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, related_name="deliveries", null=True, blank=True,
        help_text="يكتبه المخزن عند استلام الشحنة؛ الأمن العام لا يعرفه",
    )
    storage  = models.ForeignKey(MaterialStorage, on_delete=models.PROTECT, related_name="deliveries", null=True, blank=True)
    vehicle_number       = models.CharField(max_length=30, blank=True)
    driver_name          = models.CharField(max_length=100, blank=True, help_text="اسم السائق كما سجّله الأمن العام عند الوصول")
    weight_tons          = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    material_form        = models.CharField(max_length=60, blank=True, help_text="مطحون / مجروش / شكل الخامة كما كتبه المخزن")
    packing              = models.CharField(max_length=80, blank=True, help_text="التعبئة: بجزات، سايب، إلخ")
    arrived_at           = models.DateTimeField()
    decision             = models.CharField(
        max_length=25, choices=DECISION_CHOICES, null=True, blank=True,
        help_text="تُترك فارغة حتى يقرّر المعمل/مراقبة الجودة",
    )
    status               = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_ARRIVED,
        help_text="وصلت / اتعملها عينة / اتقرر — أين وصلت الشحنة في العملية",
    )
    deduction_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    notes                = models.TextField(blank=True)
    user                 = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="raw_material_deliveries")
    created_at           = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "raw_material_deliveries"
        ordering = ["-arrived_at"]

    def post_receipt(self):
        """Post the stock entry for this delivery, once, when it is accepted.

        Called when the delivery is created already accepted, and again when
        Quality Control accepts it later, so the warehouse stock never depends
        on the order in which the gate and the lab do their work.
        """
        if self.decision not in (self.DECISION_ACCEPTED, self.DECISION_ACCEPTED_WITH_DEDUCTION):
            return None
        if not self.storage_id:
            return None
        if InventoryTransaction.objects.filter(reference_delivery=self).exists():
            return None

        effective_weight = self.weight_tons
        if (
            self.decision == self.DECISION_ACCEPTED_WITH_DEDUCTION
            and self.deduction_percentage is not None
            and self.deduction_percentage > 0
        ):
            effective_weight = self.weight_tons * (1 - self.deduction_percentage / Decimal('100'))

        return InventoryTransaction.objects.create(
            material           = self.material,
            plant              = None,
            storage            = self.storage,
            movement_type      = InventoryTransaction.MOVEMENT_IN,
            accuracy_type      = InventoryTransaction.ACCURACY_EXACT,
            quantity_tons      = effective_weight,
            transaction_date   = self.arrived_at,
            reference_delivery = self,
            user               = self.user,
            notes              = "تم الإنشاء تلقائياً من استلام الشحنة",
        )

    @transaction.atomic
    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)

        if is_new:
            self.post_receipt()

    def clean(self):
        from django.core.exceptions import ValidationError
        if (
            self.decision in (self.DECISION_ACCEPTED, self.DECISION_ACCEPTED_WITH_DEDUCTION)
            and not self.storage_id
        ):
            raise ValidationError({
                "storage": "لازم تحدد المخزن لو الشحنة مقبولة أو مقبولة بخصم."
            })

    def __str__(self):
        return f"{self.material.material_name} - {self.vehicle_number}"


class InventoryTransaction(models.Model):
    MOVEMENT_IN         = "in"
    MOVEMENT_OUT        = "out"
    MOVEMENT_ADJUSTMENT = "adjustment"
    MOVEMENT_CHOICES    = [
        (MOVEMENT_IN,         "إضافة"),
        (MOVEMENT_OUT,        "صرف"),
        (MOVEMENT_ADJUSTMENT, "تسوية"),
    ]

    ACCURACY_EXACT     = "exact"
    ACCURACY_ESTIMATED = "estimated"
    ACCURACY_CHOICES   = [
        (ACCURACY_EXACT,     "دقيق"),
        (ACCURACY_ESTIMATED, "تقديري"),
    ]

    material    = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="inventory_transactions")
    # Receipts and adjustments are warehouse-level (plant is NULL); only an
    # issue to a plant records one.
    plant       = models.ForeignKey(
        'plants.Plant', on_delete=models.PROTECT, null=True, blank=True,
        related_name="inventory_transactions",
    )
    storage     = models.ForeignKey(MaterialStorage, on_delete=models.PROTECT, related_name="transactions")
    movement_type  = models.CharField(max_length=20, choices=MOVEMENT_CHOICES)
    accuracy_type  = models.CharField(max_length=20, choices=ACCURACY_CHOICES, default=ACCURACY_EXACT)
    quantity_tons  = models.DecimalField(max_digits=12, decimal_places=3)
    transaction_date = models.DateTimeField()

    reference_delivery = models.ForeignKey(
        RawMaterialDelivery, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="inventory_transactions",
    )

    user  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="inventory_transactions")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "inventory_transactions"
        ordering = ["-transaction_date"]
        permissions = [
            ("receive_stock", "Can receive stock into the warehouse"),
            ("issue_stock", "Can issue stock to a plant"),
        ]

    def __str__(self):
        return f"{self.material.material_name} - {self.get_movement_type_display()} - {self.quantity_tons} طن"


class RawMaterialLot(models.Model):
    delivery          = models.ForeignKey(RawMaterialDelivery, on_delete=models.PROTECT, related_name="lots")
    lot_number        = models.CharField(max_length=50, unique=True)
    received_quantity = models.DecimalField(max_digits=10, decimal_places=3)
    created_at        = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "raw_material_lots"
        ordering = ["-created_at"]

    def __str__(self):
        return self.lot_number


class RawMaterialSample(models.Model):
    STAGE_RECEIPT      = "receipt"
    STAGE_PRE_MILLING  = "pre_milling"
    STAGE_POST_MILLING = "post_milling"
    STAGE_CHOICES = [
        (STAGE_RECEIPT,      "عند الاستلام"),
        (STAGE_PRE_MILLING,  "قبل الطحن"),
        (STAGE_POST_MILLING, "بعد الطحن"),
    ]

    sample_stage = models.CharField(max_length=15, choices=STAGE_CHOICES, default=STAGE_RECEIPT)
    material     = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="samples")

    delivery = models.ForeignKey(
        RawMaterialDelivery, on_delete=models.CASCADE,
        related_name="samples", null=True, blank=True,
    )

    sample_number = models.PositiveIntegerField()
    sampled_at    = models.DateTimeField()
    sampled_by    = models.CharField(max_length=100, blank=True)
    user          = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="raw_material_samples")
    notes         = models.TextField(blank=True)
    lab_sample    = models.OneToOneField(
        "lab.Sample", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="raw_material_sample",
    )
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table       = "raw_material_samples"
        ordering       = ["sampled_at"]
        unique_together = (("material", "sample_stage", "sample_number"),)

    def __str__(self):
        return f"{self.material.material_name} - {self.get_sample_stage_display()} - Sample {self.sample_number}"


class RawMaterialAnalysis(models.Model):
    sample        = models.ForeignKey(RawMaterialSample, on_delete=models.CASCADE, related_name="analyses")
    test          = models.ForeignKey(MaterialTest, on_delete=models.PROTECT, related_name="results")
    result        = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    is_conforming = models.BooleanField(null=True, blank=True)
    remarks       = models.TextField(blank=True)
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table       = "raw_material_analysis"
        ordering       = ["sample", "test"]
        unique_together = (("sample", "test"),)

    def save(self, *args, **kwargs):
        specification = (
            MaterialSpecification.objects
            .filter(material=self.sample.material, test=self.test, is_active=True)
            .first()
        )
        if specification and self.result is not None:
            ok = True
            if specification.specification_min is not None and self.result < specification.specification_min:
                ok = False
            if specification.specification_max is not None and self.result > specification.specification_max:
                ok = False
            self.is_conforming = ok
        else:
            self.is_conforming = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sample} - {self.test.test_name}"

class WeighbridgeTicket(models.Model):
    """قسيمة الميزان: كل شحنة داخلة أو خارجة تُوزن، والفرق هو الصافي."""

    DIRECTION_IN = "in"
    DIRECTION_OUT = "out"
    DIRECTION_CHOICES = [
        (DIRECTION_IN, "داخلة"),
        (DIRECTION_OUT, "خارجة"),
    ]

    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES, default=DIRECTION_IN)
    delivery = models.ForeignKey(
        RawMaterialDelivery, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="weighbridge_tickets",
    )
    transaction = models.ForeignKey(
        InventoryTransaction, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="weighbridge_tickets",
    )
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="weighbridge_tickets")
    vehicle_number = models.CharField(max_length=30, blank=True, default="")
    loaded_weight = models.DecimalField(max_digits=10, decimal_places=3, verbose_name="الوزن محمّل")
    empty_weight = models.DecimalField(max_digits=10, decimal_places=3, verbose_name="الوزن فارغ")
    net_weight = models.DecimalField(max_digits=10, decimal_places=3, editable=False, default=0)
    weighed_at = models.DateTimeField(verbose_name="وقت الوزن")
    weighed_by = models.CharField(max_length=100, blank=True, default="", verbose_name="من قام بالوزن")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "raw_material_weighbridge_tickets"
        ordering = ["-weighed_at", "-pk"]
        verbose_name = "قسيمة ميزان"
        verbose_name_plural = "قسائم الميزان"

    def __str__(self):
        return f"{self.vehicle_number or self.material.material_name} — {self.net_weight} طن"

    def save(self, *args, **kwargs):
        self.net_weight = (self.loaded_weight or 0) - (self.empty_weight or 0)
        super().save(*args, **kwargs)

