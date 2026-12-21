from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from plants.tenancy import CompanyScopedOrderManager


# ---------------------------------------------------------------------------
# Customer
# ---------------------------------------------------------------------------

class Customer(models.Model):
    customer_code = models.CharField(max_length=30, unique=True)
    customer_name = models.CharField(max_length=200)
    contact_person = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    credit_limit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    payment_terms = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, default="active")

    class Meta:
        db_table = "orders_customers"
        ordering = ["customer_name"]

    def __str__(self):
        return f"{self.customer_code} — {self.customer_name}"


# ---------------------------------------------------------------------------
# Sales Price List
# ---------------------------------------------------------------------------

class SalesPriceList(models.Model):
    product = models.ForeignKey("finished_products.Product", on_delete=models.PROTECT)
    packaging_type = models.ForeignKey("factory.PackingType", on_delete=models.PROTECT)
    customer_type = models.CharField(max_length=50, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="EGP")
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "orders_price_lists"


# ---------------------------------------------------------------------------
# Quotation
# ---------------------------------------------------------------------------

class Quotation(models.Model):
    STATUS_DRAFT = "draft"
    STATUS_SENT = "sent"
    STATUS_ACCEPTED = "accepted"
    STATUS_REJECTED = "rejected"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_SENT, "Sent"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_EXPIRED, "Expired"),
    ]

    quotation_number = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="quotations")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    valid_until = models.DateField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "orders_quotations"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.quotation_number} — {self.customer.customer_name}"


class QuotationLine(models.Model):
    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey("finished_products.Product", on_delete=models.PROTECT)
    packaging_type = models.ForeignKey("factory.PackingType", on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=10, decimal_places=3)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "orders_quotation_lines"


# ---------------------------------------------------------------------------
# Sales Order (existing, expanded)
# ---------------------------------------------------------------------------

class SalesOrder(models.Model):
    GRADE_POLICY_ANY = "any"
    GRADE_POLICY_FIXED = "fixed"
    GRADE_POLICY_OPEN_AT_PACKING = "open_at_packing"
    GRADE_POLICY_CHOICES = [
        (GRADE_POLICY_ANY, "Open — any grade within same classification"),
        (GRADE_POLICY_FIXED, "Fixed on specific grade"),
        (GRADE_POLICY_OPEN_AT_PACKING, "Determined at packing time"),
    ]

    BATCH_SOURCE_PRODUCTION = "production"
    BATCH_SOURCE_WAREHOUSE = "warehouse"
    BATCH_SOURCE_CHOICES = [
        (BATCH_SOURCE_PRODUCTION, "From Production"),
        (BATCH_SOURCE_WAREHOUSE, "From Warehouse"),
    ]

    STATUS_DRAFT = "draft"
    STATUS_CONFIRMED = "confirmed"
    STATUS_STOCK_RESERVED = "stock_reserved"
    STATUS_PARTIAL_DELIVERY = "partially_delivered"
    STATUS_FULL_DELIVERY = "fully_delivered"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_CONFIRMED, "Confirmed"),
        (STATUS_STOCK_RESERVED, "Stock Reserved"),
        (STATUS_PARTIAL_DELIVERY, "Partially Delivered"),
        (STATUS_FULL_DELIVERY, "Fully Delivered"),
        (STATUS_CLOSED, "Closed"),
    ]

    order_number = models.CharField(max_length=50, unique=True)
    company = models.ForeignKey(
        "plants.Company", on_delete=models.PROTECT, null=True, blank=True,
        related_name="sales_orders", help_text="الشركة التي تتبعها الطلبية",
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="sales_orders"
    )
    customer_name = models.CharField(max_length=150)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    product_classification = models.ForeignKey(
        "shared_definitions.QualityGrade", on_delete=models.PROTECT, related_name="sales_orders"
    )
    fixed_grade = models.ForeignKey(
        "factory.Grade", on_delete=models.PROTECT, null=True, blank=True, related_name="fixed_sales_orders"
    )
    grade_policy = models.CharField(max_length=20, choices=GRADE_POLICY_CHOICES)
    batch_source = models.CharField(max_length=20, choices=BATCH_SOURCE_CHOICES)
    total_quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.CharField(max_length=20, default="tons")
    is_export = models.BooleanField(default=False, help_text="طلبية تصدير — مستنداتها ومتابعتها منفصلة")
    export_destination = models.CharField(max_length=100, blank=True, default="",
                                          help_text="دولة/ميناء الوصول لطلبيات التصدير")
    created_at = models.DateTimeField(auto_now_add=True)

    # الطلبيات مقفولة على الشركة الحالية زي المصانع
    objects = CompanyScopedOrderManager()
    all_companies = models.Manager()

    class Meta:
        db_table = "sales_orders"

    def __str__(self):
        return f"{self.order_number} - {self.customer_name}"


class SalesOrderLine(models.Model):
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey("finished_products.Product", on_delete=models.PROTECT)
    plant = models.ForeignKey("plants.Plant", on_delete=models.PROTECT, related_name="order_lines")
    packaging_type = models.ForeignKey("factory.PackingType", on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=10, decimal_places=3)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "orders_sales_order_lines"


class OrderPlantAllocation(models.Model):
    """Tracks which plant produces what portion of an order — currently active allocation."""
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="plant_allocations")
    plant = models.ForeignKey("plants.Plant", on_delete=models.PROTECT, related_name="order_allocations")
    allocated_quantity = models.DecimalField(max_digits=12, decimal_places=3)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "order_plant_allocations"
        unique_together = (("order", "plant"),)

    def __str__(self):
        return f"{self.order.order_number} → {self.plant.plant_name}: {self.allocated_quantity}"


class OrderPlantAllocationChangeLog(models.Model):
    """Audit log for all plant reallocation changes — full traceability."""
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="allocation_logs")
    from_plant = models.ForeignKey(
        "plants.Plant", on_delete=models.PROTECT, null=True, blank=True, related_name="allocation_logs_from"
    )
    to_plant = models.ForeignKey(
        "plants.Plant", on_delete=models.PROTECT, related_name="allocation_logs_to"
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    reason = models.TextField(blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="order_reallocations"
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "order_plant_allocation_change_log"
        ordering = ["-changed_at"]

    def __str__(self):
        return f"{self.order.order_number}: {self.from_plant} → {self.to_plant} ({self.quantity})"


class OrderMovement(models.Model):
    MOVEMENT_PRODUCTION = "production"
    MOVEMENT_HANDOVER = "handover"
    MOVEMENT_STAGING = "staging"
    MOVEMENT_LOADING = "loading"
    MOVEMENT_TYPE_CHOICES = [
        (MOVEMENT_PRODUCTION, "Production"),
        (MOVEMENT_HANDOVER, "Handover to Warehouse"),
        (MOVEMENT_STAGING, "Staging"),
        (MOVEMENT_LOADING, "Loading"),
    ]

    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="movements")
    movement_type = models.CharField(max_length=20, choices=MOVEMENT_TYPE_CHOICES)
    grade = models.ForeignKey("factory.Grade", on_delete=models.PROTECT, null=True, blank=True, related_name="order_movements")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    source_plant = models.ForeignKey("plants.Plant", on_delete=models.PROTECT, related_name="order_movements_out")
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "order_movements"
        ordering = ["-occurred_at"]

    def __str__(self):
        return f"{self.order.order_number} - {self.get_movement_type_display()} - {self.quantity}"

class OrderBatchAllocation(models.Model):
    """تخصيص باتش جودة معتمد لطلبية — ده اللي بيمنع بيع نفس الباتش لطلبية تانية."""

    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="batch_allocations")
    batch = models.ForeignKey(
        "factory.QualityBatch", on_delete=models.PROTECT, related_name="order_allocations",
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="batch_allocations",
    )
    allocated_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "orders_batch_allocations"
        unique_together = (("order", "batch"),)
        ordering = ["-allocated_at"]

    def __str__(self):
        return f"{self.order.order_number} ← {self.batch.batch_code} ({self.quantity})"


class ShipmentTolerance(models.Model):
    """هامش السماحية بين الوزن المخطط ووزن ميزان البسيكول الفعلي.

    صف بمصنع = هامش هذا المصنع، وصف بدون مصنع = الهامش الافتراضي لكل المصانع.
    """

    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.CASCADE, null=True, blank=True,
        related_name="shipment_tolerances",
        help_text="فارغ = الهامش الافتراضي لكل المصانع",
    )
    percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.50"),
        help_text="نسبة السماحية المسموح بها بين الوزن المخطط والوزن الفعلي",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "orders_shipment_tolerance"
        unique_together = (("plant",),)

    def __str__(self):
        return f"{self.plant.plant_name if self.plant_id else 'كل المصانع'} — {self.percent}%"

    @classmethod
    def for_plant(cls, plant):
        if plant is not None:
            row = cls.objects.filter(plant=plant).first()
            if row is not None:
                return row.percent
        row = cls.objects.filter(plant__isnull=True).first()
        return row.percent if row is not None else Decimal("0.50")


class Shipment(models.Model):
    """شحنة خارجة: تحميل باتش مخصّص لطلبية، بوزن ميزان البسيكول ورقم السيل الأمني.

    السلسلة: طلبية ← تخصيص باتش ← شحنة (تحميل) ← وزن فعلي ← سيل ← قفل وإصدار المستندات.
    القفل ممنوع لو الوزن الفعلي خارج هامش السماحية لحد ما حد يعتمد الفرق.
    """

    STATUS_PREPARED = "prepared"
    STATUS_LOADED = "loaded"
    STATUS_LOCKED = "locked"
    STATUS_CHOICES = [
        (STATUS_PREPARED, "جاهزة للتحميل"),
        (STATUS_LOADED, "اتحمّلت — في انتظار القفل"),
        (STATUS_LOCKED, "مقفولة وصدرت مستنداتها"),
    ]

    order = models.ForeignKey(
        SalesOrder, on_delete=models.PROTECT, related_name="shipments",
    )
    allocation = models.ForeignKey(
        OrderBatchAllocation, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shipments",
    )
    batch = models.ForeignKey(
        "factory.QualityBatch", on_delete=models.PROTECT, related_name="shipments",
    )
    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.PROTECT, related_name="shipments",
    )
    truck_number = models.CharField(max_length=30, blank=True, default="")
    driver_name = models.CharField(max_length=100, blank=True, default="")
    planned_tons = models.DecimalField(max_digits=12, decimal_places=3)
    actual_tons = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    tolerance_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    packages_expected = models.PositiveIntegerField(null=True, blank=True,
                                                    help_text="عدد العبوات المطلوب حسب أمر التخصيص")
    packages_counted = models.PositiveIntegerField(null=True, blank=True,
                                                   help_text="العدد الذي عده التحضير فعليًا")
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shipments_prepared",
    )
    prepared_at = models.DateTimeField(null=True, blank=True)
    preparation_notes = models.TextField(blank=True, default="")
    seal_number = models.CharField(max_length=60, blank=True, default="")
    seal_intact = models.BooleanField(default=True, help_text="السيل سليم عند الخروج")
    weight_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shipment_weight_approvals",
    )
    weight_approved_at = models.DateTimeField(null=True, blank=True)
    weight_approval_note = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PREPARED)
    loaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shipments_loaded",
    )
    loaded_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shipments_locked",
    )
    locked_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="shipments_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "orders_shipments"
        ordering = ["-created_at"]
        permissions = [
            ("prepare_shipment", "يحضّر الشحنة ويطابق العبوات والعدد"),
            ("load_shipment", "يحمّل الشحنة ويسجّل الوزن والسيل"),
            ("approve_weight_difference", "يعتمد فرق الوزن خارج السماحية"),
        ]

    def __str__(self):
        return f"شحنة {self.truck_number or self.pk} — {self.order.order_number}"

    @property
    def difference_tons(self):
        if self.actual_tons is None:
            return None
        return self.actual_tons - self.planned_tons

    @property
    def difference_percent(self):
        if self.actual_tons is None or not self.planned_tons:
            return None
        return (self.actual_tons - self.planned_tons) / self.planned_tons * 100

    @property
    def within_tolerance(self):
        pct = self.difference_percent
        if pct is None:
            return True
        return abs(pct) <= (self.tolerance_percent or Decimal("0"))

    @property
    def is_prepared(self):
        return self.prepared_at is not None

    @property
    def packages_match(self):
        if self.packages_expected is None or self.packages_counted is None:
            return False
        return self.packages_expected == self.packages_counted

    def prepare(self, user, packages_expected, packages_counted, notes=""):
        self.packages_expected = packages_expected
        self.packages_counted = packages_counted
        self.preparation_notes = notes or ""
        self.prepared_by = user
        self.prepared_at = timezone.now()
        self.save(update_fields=[
            "packages_expected", "packages_counted", "preparation_notes",
            "prepared_by", "prepared_at",
        ])

    @property
    def needs_approval(self):
        return self.actual_tons is not None and not self.within_tolerance and self.weight_approved_at is None

    @property
    def can_load(self):
        return self.status == self.STATUS_PREPARED and self.is_prepared

    @property
    def can_lock(self):
        if self.status != self.STATUS_LOADED:
            return False
        if not self.seal_number:
            return False
        return self.within_tolerance or self.weight_approved_at is not None

    def record_loading(self, user, actual_tons, seal_number, seal_intact, truck_number="", driver_name="", notes=""):
        self.actual_tons = actual_tons
        self.tolerance_percent = ShipmentTolerance.for_plant(self.plant)
        self.seal_number = (seal_number or "")[:60]
        self.seal_intact = bool(seal_intact)
        if truck_number:
            self.truck_number = truck_number[:30]
        if driver_name:
            self.driver_name = driver_name[:100]
        if notes:
            self.notes = (self.notes + "\n" + notes).strip() if self.notes else notes
        self.status = self.STATUS_LOADED
        self.loaded_by = user
        self.loaded_at = timezone.now()
        self.save()

    def approve_weight(self, user, note):
        self.weight_approved_by = user
        self.weight_approved_at = timezone.now()
        self.weight_approval_note = note or ""
        self.save(update_fields=["weight_approved_by", "weight_approved_at", "weight_approval_note"])

    def lock(self, user):
        if not self.can_lock:
            raise ValueError("الشحنة مش جاهزة للقفل")
        self.status = self.STATUS_LOCKED
        self.locked_by = user
        self.locked_at = timezone.now()
        self.save(update_fields=["status", "locked_by", "locked_at"])
