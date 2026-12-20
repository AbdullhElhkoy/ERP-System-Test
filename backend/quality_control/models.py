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

    plant = models.ForeignKey(
        Plant, on_delete=models.CASCADE, related_name="qc_physical_tests",
        verbose_name=_("Plant"),
    )
    product = models.ForeignKey(
        "finished_products.Product", on_delete=models.PROTECT, null=True, blank=True,
        related_name="qc_physical_tests", verbose_name=_("Product"),
    )
    ton = models.ForeignKey(
        "factory.Ton", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="qc_physical_tests", verbose_name=_("Batch (ton)"),
        help_text=_("Optional: the batch this test was run on, while it is still in production"),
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
    def verdict(self):
        if self.result is None or (self.spec_min is None and self.spec_max is None):
            return self.VERDICT_UNKNOWN
        if (self.spec_min is not None and self.result < self.spec_min) or (
            self.spec_max is not None and self.result > self.spec_max
        ):
            return self.VERDICT_OUT
        return self.VERDICT_IN
