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


class WorkMessage(models.Model):
    """رسالة داخلية مربوطة بسجل عمل: لوط، باتش، طلبية، عينة، شحنة."""

    body = models.TextField()
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="work_messages")
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="work_messages",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "core_work_messages"
        ordering = ["created_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return (self.body or "")[:40]

    @classmethod
    def for_object(cls, obj):
        return cls.objects.filter(
            content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk
        ).select_related("author")


class Notification(models.Model):
    """إشعار: انتهاء مرحلة، نتيجة خارج الحدود، رسالة داخلية، أو تخصيص باتش."""

    KIND_STAGE = "stage"
    KIND_OUT_OF_LIMIT = "out_of_limit"
    KIND_MESSAGE = "message"
    KIND_ALLOCATION = "allocation"
    KIND_CHOICES = [
        (KIND_STAGE, "انتهاء مرحلة"),
        (KIND_OUT_OF_LIMIT, "نتيجة خارج الحدود"),
        (KIND_MESSAGE, "رسالة داخلية"),
        (KIND_ALLOCATION, "تخصيص باتش"),
    ]

    LEVEL_INFO = "info"
    LEVEL_WARNING = "warning"
    LEVEL_CHOICES = [(LEVEL_INFO, "عادي"), (LEVEL_WARNING, "تنبيه")]

    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=KIND_STAGE)
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default=LEVEL_INFO)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    url = models.CharField(max_length=300, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
        related_name="notifications", help_text="فارغ = لكل المستخدمين المصرح لهم",
    )
    content_type = models.ForeignKey(
        ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications",
    )
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "core_notifications"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @classmethod
    def unread_for(cls, user):
        from django.db.models import Q

        qs = cls.objects.filter(read_at__isnull=True)
        if user is not None and user.is_authenticated:
            return qs.filter(Q(user__isnull=True) | Q(user=user))
        return qs.filter(user__isnull=True)

    @classmethod
    def for_user(cls, user):
        from django.db.models import Q

        if user is not None and user.is_authenticated:
            return cls.objects.filter(Q(user__isnull=True) | Q(user=user))
        return cls.objects.filter(user__isnull=True)
