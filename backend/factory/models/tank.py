from decimal import Decimal

from django.db import models
from django.utils.translation import gettext_lazy as _

from plants.models import Plant
from employees.models import ShiftType
from .shared import TestDefinition


class Tank(models.Model):
    """A tank (تنك) inside a plant. Reaction readings and tank samples are taken from it."""

    plant = models.ForeignKey(
        Plant, on_delete=models.CASCADE, related_name="factory_tanks",
        verbose_name=_("Plant"),
    )
    code = models.CharField(
        max_length=20,
        verbose_name=_("Tank number"),
        help_text=_("The number written on the tank, for example T102"),
    )
    name = models.CharField(max_length=100, blank=True, default="", verbose_name=_("Tank name"))
    is_active = models.BooleanField(default=True, verbose_name=_("Active"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "factory_tanks"
        ordering = ["plant", "code", "pk"]
        unique_together = (("plant", "code"),)
        verbose_name = _("Tank")
        verbose_name_plural = _("Tanks")

    def __str__(self):
        return f"{self.code} - {self.name}" if self.name else self.code


class TankSample(models.Model):
    """A sample taken from a tank and sent to the lab."""

    tank = models.ForeignKey(Tank, on_delete=models.PROTECT, related_name="samples")
    sample_number = models.PositiveIntegerField(default=1, verbose_name=_("Sample number"))
    sampled_at = models.DateTimeField(verbose_name=_("Sample date"))
    shift = models.ForeignKey(
        ShiftType, on_delete=models.SET_NULL, null=True, blank=True,
        db_column="shift_id", related_name="factory_tank_samples",
        verbose_name=_("Shift"),
    )
    sampled_by = models.CharField(max_length=100, blank=True, default="", verbose_name=_("Sampled by"))
    notes = models.TextField(blank=True, verbose_name=_("Notes"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "factory_tank_samples"
        ordering = ["-sampled_at", "-pk"]
        unique_together = (("tank", "sample_number"),)
        verbose_name = _("Tank sample")
        verbose_name_plural = _("Tank samples")

    def __str__(self):
        return f"{self.tank.code} - #{self.sample_number}"


class TankSampleResult(models.Model):
    """A lab result recorded against a tank sample."""

    sample = models.ForeignKey(TankSample, on_delete=models.CASCADE, related_name="results")
    test = models.ForeignKey(TestDefinition, on_delete=models.PROTECT, related_name="tank_sample_results")
    result = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)

    class Meta:
        db_table = "factory_tank_sample_results"
        unique_together = (("sample", "test"),)
        verbose_name = _("Tank sample result")
        verbose_name_plural = _("Tank sample results")

    def __str__(self):
        return f"{self.sample} - {self.test}: {self.result}"
