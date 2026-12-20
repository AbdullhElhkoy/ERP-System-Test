from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from plants.models import Plant


class QualityDecision(models.Model):
    """QC decision for a lab sample — one decision per sample."""
    DECISION_CONFORM = "conform"
    DECISION_CONFORM_WITH_DEDUCTION = "conform_with_deduction"
    DECISION_REJECT = "reject"
    DECISION_HOLD = "hold"
    DECISION_CHOICES = [
        (DECISION_CONFORM, "Conform"),
        (DECISION_CONFORM_WITH_DEDUCTION, "Conform with Deduction"),
        (DECISION_REJECT, "Reject"),
        (DECISION_HOLD, "Hold"),
    ]

    sample = models.OneToOneField(
        "lab.Sample", on_delete=models.CASCADE, related_name="quality_decision"
    )
    suggested_decision = models.CharField(max_length=30, choices=DECISION_CHOICES, blank=True)
    suggested_by_rule = models.ForeignKey(
        "factory.ConformityRule", on_delete=models.SET_NULL, null=True, blank=True
    )
    final_decision = models.CharField(max_length=30, choices=DECISION_CHOICES)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    decided_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField(blank=True)

    class Meta:
        db_table = "quality_control_decisions"

    def __str__(self):
        return f"{self.sample.sample_code} → {self.final_decision}"


class ProductPhysicalTest(models.Model):
    """A physical test Quality Control runs on a product.

    Its own record, not a field on something else: test, result, the
    specification limits it was judged against, when, by whom, and the product
    (or the batch) it was run on.
    """

    VERDICT_IN = "in"
    VERDICT_OUT = "out"
    VERDICT_UNKNOWN = "unknown"

    SUBJECT_RAW_MATERIAL = "raw_material"
    SUBJECT_PRODUCT = "product"
    SUBJECT_WATER = "water"
    SUBJECT_OTHER = "other"
    SUBJECT_CHOICES = [
        (SUBJECT_RAW_MATERIAL, "خامة"),
        (SUBJECT_PRODUCT, "منتج"),
        (SUBJECT_WATER, "مياه"),
        (SUBJECT_OTHER, "أخرى"),
    ]

    plant = models.ForeignKey(
        Plant, on_delete=models.CASCADE, related_name="qc_physical_tests",
        verbose_name=_("Plant"),
    )
    subject_type = models.CharField(
        max_length=20, choices=SUBJECT_CHOICES, default=SUBJECT_OTHER,
        verbose_name=_("Subject type"),
    )
    subject_material = models.ForeignKey(
        "raw_materials.Material", on_delete=models.PROTECT, null=True, blank=True,
        related_name="qc_physical_tests", verbose_name=_("Raw material"),
        help_text=_("Pick it when the subject is a raw material that already has a record"),
    )
    subject_product = models.ForeignKey(
        "finished_products.Product", on_delete=models.PROTECT, null=True, blank=True,
        related_name="qc_physical_tests", verbose_name=_("Product"),
        help_text=_("Pick it when the subject is a product that already has a record"),
    )
    subject_label = models.CharField(
        max_length=150, blank=True, default="", verbose_name=_("Subject"),
        help_text=_("Free text for anything without a record: water, a batch, a sample"),
    )
    test = models.ForeignKey(
        "factory.TestDefinition", on_delete=models.PROTECT,
        related_name="qc_physical_tests", verbose_name=_("Test"),
    )
    result = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True, verbose_name=_("Result")
    )
    spec_min = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True, verbose_name=_("Specification min")
    )
    spec_max = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True, verbose_name=_("Specification max")
    )
    tested_at = models.DateTimeField(verbose_name=_("Test date"))
    tested_by = models.CharField(max_length=100, blank=True, default="", verbose_name=_("Tested by"))
    notes = models.TextField(blank=True, verbose_name=_("Notes"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "quality_control_product_physical_tests"
        ordering = ["-tested_at", "-pk"]
        verbose_name = _("Product physical test")
        verbose_name_plural = _("Product physical tests")

    def __str__(self):
        return f"{self.test} — {self.result}"

    def save(self, *args, **kwargs):
        # Keep the limits the result was judged against, taken from the plant's
        # conformity rules the first time the row is saved.
        if (self.spec_min is None and self.spec_max is None) and self.plant_id and self.test_id:
            from factory.models import ConformityRule

            rule = (
                ConformityRule.objects.filter(plant_id=self.plant_id, test_id=self.test_id)
                .order_by("pk")
                .first()
            )
            if rule:
                self.spec_min = rule.min_value
                self.spec_max = rule.max_value
        super().save(*args, **kwargs)

    @property
    def subject_display(self):
        if self.subject_type == self.SUBJECT_RAW_MATERIAL and self.subject_material_id:
            return self.subject_material.material_name
        if self.subject_type == self.SUBJECT_PRODUCT and self.subject_product_id:
            return self.subject_product.product_name
        if self.subject_label:
            return self.subject_label
        return self.get_subject_type_display()

    @property
    def verdict(self):
        if self.result is None or (self.spec_min is None and self.spec_max is None):
            return self.VERDICT_UNKNOWN
        if (self.spec_min is not None and self.result < self.spec_min) or (
            self.spec_max is not None and self.result > self.spec_max
        ):
            return self.VERDICT_OUT
        return self.VERDICT_IN


class NonConformanceReport(models.Model):
    """تقرير عدم مطابقة (NCR): حالة واحدة، مربوطة بالباتش أو الطلبية أو العينة."""

    DISPOSITION_REWORK = "rework"
    DISPOSITION_REJECT = "reject"
    DISPOSITION_DEDUCTION = "accept_with_deduction"
    DISPOSITION_RETURN = "return"
    DISPOSITION_CHOICES = [
        (DISPOSITION_REWORK, "إعادة تشغيل"),
        (DISPOSITION_REJECT, "رفض"),
        (DISPOSITION_DEDUCTION, "قبول بخصم"),
        (DISPOSITION_RETURN, "إرجاع للمورد"),
    ]

    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = [(STATUS_OPEN, "مفتوح"), (STATUS_CLOSED, "مقفول")]

    ncr_number = models.CharField(max_length=30, unique=True, blank=True)
    batch = models.ForeignKey(
        "factory.QualityBatch", on_delete=models.PROTECT, null=True, blank=True,
        related_name="ncr_reports",
    )
    order = models.ForeignKey(
        "orders.SalesOrder", on_delete=models.PROTECT, null=True, blank=True,
        related_name="ncr_reports",
    )
    sample = models.ForeignKey(
        "lab.Sample", on_delete=models.PROTECT, null=True, blank=True,
        related_name="ncr_reports",
    )
    quantity_tons = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    description = models.TextField()
    root_cause = models.TextField(blank=True)
    action_taken = models.TextField(blank=True)
    disposition = models.CharField(max_length=30, choices=DISPOSITION_CHOICES, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ncrs_opened",
    )
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ncrs_closed",
    )
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "quality_non_conformance_reports"
        ordering = ["-opened_at"]

    def __str__(self):
        return self.ncr_number or f"NCR-{self.pk}"

    def save(self, *args, **kwargs):
        if not self.ncr_number:
            from django.utils import timezone

            year = timezone.localdate().year
            count = NonConformanceReport.objects.filter(opened_at__year=year).count() + 1
            self.ncr_number = f"NCR-{year}-{count:03d}"
        super().save(*args, **kwargs)
