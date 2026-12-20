"""صور المراحل: صورة مرتبطة باللوط أو الباتش أو الطلبية أو العينة أو الشحنة.

كل مرحلة ليها صورتها: العينة، التحليل، الفحص الظاهري، التخزين، التعبئة، التحميل،
والحاويات والسيلات. الصورة مربوطة بالسجل نفسه عن طريق GenericForeignKey.
"""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Q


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
    """إشعار: انتهاء مرحلة، نتيجة خارج الحدود، رسالة داخلية، أو تخصيص باتش.

    الإشعار موجّه لمرحلة (stage_key) في مصنع (plant) ولإدارة (department)،
    والمستلمون في NotificationRecipient. الإشعار اللي ملوش مستلمين بيتسجل
    «غير مسند» بدل ما يختفي، وبيظهر لحد عنده صلاحية رؤية كل الإشعارات.
    """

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
    stage_key = models.CharField(max_length=40, blank=True, default="")
    department = models.ForeignKey(
        "plants.Department", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="notifications", help_text="الإدارة المسؤولة عن المرحلة التي يخصّها الإشعار",
    )
    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="notifications", help_text="المصنع الذي يخصّه الإشعار",
    )
    unassigned = models.BooleanField(
        default=False,
        help_text="المرحلة مش مسندة لحد — الإشعار مسجّل ومش موجّه، وبيظهر لصاحب صلاحية رؤية الكل",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
        related_name="notifications", help_text="فارغ = موجه للمرحلة والإدارة، مش لشخص بعينه",
    )
    content_type = models.ForeignKey(
        ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications",
    )
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "core_notifications"
        ordering = ["-created_at"]
        permissions = [("view_all_notifications", "يرى كل الإشعارات")]

    def __str__(self):
        return self.title

    @property
    def stage_label(self):
        from .stages import stage_label

        return stage_label(self.stage_key) if self.stage_key else ""

    @property
    def is_read(self):
        return bool(getattr(self, "mine_read_at", None))

    @classmethod
    def sees_everything(cls, user):
        if user is None or not getattr(user, "is_authenticated", False):
            return False
        return bool(user.is_superuser or user.has_perm("core.view_all_notifications"))

    @classmethod
    def inbox(cls, user):
        """الإشعارات اللي تخصّ المستخدم ده: اللي موجّه له شخصيًا أو لمرحلته وإدارته ومصنعه."""
        if cls.sees_everything(user):
            return cls.objects.all()
        if user is None or not user.is_authenticated:
            return cls.objects.none()
        return cls.objects.filter(Q(recipients__user=user) | Q(user=user)).distinct()

    @classmethod
    def unread_for(cls, user):
        qs = cls.inbox(user)
        if cls.sees_everything(user):
            return qs.exclude(recipients__user=user, recipients__read_at__isnull=False).distinct()
        return qs.filter(recipients__user=user, recipients__read_at__isnull=True).distinct()

    @classmethod
    def for_user(cls, user):
        return cls.inbox(user)

    @classmethod
    def mark_all_read(cls, user):
        from django.utils import timezone as _tz

        if user is None or not user.is_authenticated:
            return 0
        rows = cls.unread_for(user)
        count = 0
        for note in rows:
            recipient, _ = NotificationRecipient.objects.get_or_create(
                notification=note, user=user,
            )
            if recipient.read_at is None:
                recipient.read_at = _tz.now()
                recipient.save(update_fields=["read_at"])
                count += 1
        return count


class NotificationRecipient(models.Model):
    """مستلم الإشعار: صف لكل شخص، وقراءته الخاصة بيه."""

    notification = models.ForeignKey(
        Notification, on_delete=models.CASCADE, related_name="recipients",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_inbox",
    )
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "core_notification_recipients"
        unique_together = (("notification", "user"),)

    def __str__(self):
        return f"{self.user} — {self.notification_id}"


class StageDepartment(models.Model):
    """الإدارة المسؤولة عن مرحلة — تُسند من الشاشة، ومنها تُحسب مستلمو الإشعارات."""

    stage_key = models.CharField(max_length=40, help_text="مفتاح المرحلة من سجل المراحل")
    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.CASCADE, null=True, blank=True,
        related_name="stage_departments",
        help_text="فارغ = كل المصانع",
    )
    department = models.ForeignKey(
        "plants.Department", on_delete=models.PROTECT, null=True, blank=True,
        related_name="stage_assignments",
        help_text="فارغ = المرحلة مش مسندة لإدارة بعد",
    )
    notes = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "core_stage_departments"
        unique_together = (("stage_key", "plant"),)

    def __str__(self):
        return f"{self.stage_key} → {self.department or 'غير مسندة'}"


class ResetAudit(models.Model):
    """سجل واحد لكل تصفير — في جدول بره الجداول اللي بتتمسح."""

    run_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="reset_runs",
    )
    run_by_label = models.CharField(max_length=150, blank=True, default="")
    run_at = models.DateTimeField(auto_now_add=True)
    plants_removed = models.PositiveIntegerField(default=0)
    rows_removed = models.PositiveIntegerField(default=0)
    detail = models.TextField(blank=True, default="")

    class Meta:
        db_table = "core_reset_audit"
        ordering = ["-run_at"]

    def __str__(self):
        return f"تصفير {self.run_at:%Y-%m-%d %H:%M} — {self.run_by_label}"
