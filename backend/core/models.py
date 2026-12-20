"""صور المراحل: صورة مرتبطة باللوط أو الباتش أو الطلبية أو العينة أو الشحنة.

كل مرحلة ليها صورتها: العينة، التحليل، الفحص الظاهري، التخزين، التعبئة، التحميل،
والحاويات والسيلات. الصورة مربوطة بالسجل نفسه عن طريق GenericForeignKey.
"""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


class StagePhoto(models.Model):
    STAGE_SAMPLE = "sample"
    STAGE_ANALYSIS = "analysis"
    STAGE_VISUAL = "visual"
    STAGE_STORAGE = "storage"
    STAGE_PACKING = "packing"
    STAGE_LOADING = "loading"
    STAGE_CONTAINER = "container"
    STAGE_OTHER = "other"
    STAGE_CHOICES = [
        (STAGE_SAMPLE, "العينة"),
        (STAGE_ANALYSIS, "التحليل"),
        (STAGE_VISUAL, "الفحص الظاهري"),
        (STAGE_STORAGE, "التخزين"),
        (STAGE_PACKING, "التعبئة"),
        (STAGE_LOADING, "التحميل"),
        (STAGE_CONTAINER, "الحاوية / السيل"),
        (STAGE_OTHER, "أخرى"),
    ]

    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default=STAGE_OTHER)
    image = models.ImageField(upload_to="stage_photos/%Y/%m/")
    caption = models.CharField(max_length=200, blank=True)

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="stage_photos")
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="stage_photos",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "core_stage_photos"
        ordering = ["-uploaded_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"{self.get_stage_display()} — {self.caption or self.pk}"

    @classmethod
    def for_object(cls, obj):
        return cls.objects.filter(
            content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk
        )
