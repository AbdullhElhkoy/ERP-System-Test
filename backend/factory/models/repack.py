"""سجل إعادة التعبئة وتغيير الدرجة على الباتش: الحالة القديمة بتتسجل قبل التغيير.

تغيير التعبئة أو الدرجة على باتش معتمد مش بيمسح اللي كان: كل تغيير بيبقى صف
فيه القديم والجديد والكمية والسبب ومين عمله وامتى، والباتش بيوري السجل ده.
"""

from django.conf import settings
from django.db import models


class RepackRecord(models.Model):
    """صف واحد لكل إعادة تعبئة أو تغيير درجة على باتش."""

    KIND_REPACK = "repack"
    KIND_GRADE = "grade"
    KIND_CHOICES = [
        (KIND_REPACK, "إعادة تعبئة"),
        (KIND_GRADE, "تغيير درجة"),
    ]

    batch = models.ForeignKey(
        "factory.QualityBatch", on_delete=models.CASCADE, related_name="repacks"
    )
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=KIND_REPACK)

    old_packing_type = models.ForeignKey(
        "factory.PackingType", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="repacks_from",
    )
    new_packing_type = models.ForeignKey(
        "factory.PackingType", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="repacks_to",
    )
    old_grade = models.ForeignKey(
        "factory.Grade", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="grade_changes_from",
    )
    new_grade = models.ForeignKey(
        "factory.Grade", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="grade_changes_to",
    )

    old_quantity_tons = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    new_quantity_tons = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)

    reason = models.TextField(blank=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="repack_records",
    )
    done_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "factory_repack_records"
        ordering = ["-done_at", "-pk"]

    def __str__(self):
        return f"{self.batch.batch_code} — {self.get_kind_display()}"
