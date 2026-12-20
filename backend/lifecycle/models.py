"""دورة حياة الموظف: ثلاث طبقات منفصلة، كل طبقة لها جهة تملكها.

1. الهيكل (HR): القطاع والإدارة والقسم والوردية الأصلية — تكتبها HR عند التعيين
   أو الترقية أو النقل، وتُقرأ من hr.HREmployeeProfile و plants.OrgPosition.
2. التشغيل (الإدارة): وردية اليوم، والمصانع التي يعمل عليها، ومجال العمل، وهل
   يدخل نتائج — بيانات يومية لكل شخص، ليست جزءًا من الشجرة التنظيمية، وتتغير
   بدون أي تدخل من IT أو من شاشة الأدمن.
3. الحساب (IT): تسجيل الدخول نفسه، منفصل تمامًا عن سجل الموظف.

الصلاحيات مشتقة: الوظيفة (المسمى والمهام) تحدد ما يفعل، وقائمة المصانع تحدد
أين يعمل. تغيير الوظيفة أو النقل أو تغيير المصانع يعيد حسابها بلا خطوة يدوية.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone


class LifecycleStatus(models.TextChoices):
    RECORDED = "recorded", "مسجّل لدى HR — بدون حساب"
    ACCOUNT_ACTIVE = "account_active", "الحساب مفعّل"
    PERMISSIONS_SET = "permissions_set", "الصلاحيات مضبوطة"


class EmployeeLifecycle(models.Model):
    """حالة الموظف في دورة حياته، مربوطة بسجل HR الواحد."""

    employee = models.OneToOneField(
        "employees.Employee", on_delete=models.CASCADE,
        related_name="lifecycle", db_column="employee_id",
    )
    status = models.CharField(
        max_length=20, choices=LifecycleStatus.choices, default=LifecycleStatus.RECORDED,
    )
    recorded_at = models.DateTimeField(null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="lifecycle_records_made",
        help_text="موظف HR الذي سجّل البيانات",
    )
    account_linked_at = models.DateTimeField(null=True, blank=True)
    permissions_configured_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lifecycle_employee_state"
        verbose_name = "Employee lifecycle state"
        verbose_name_plural = "Employee lifecycle states"

    def __str__(self):
        return f"{self.employee} — {self.get_status_display()}"

    def sync_status(self, save=True):
        """يحدّث الحالة من الواقع: وجود الحساب ثم ضبط الصلاحيات."""
        has_account = EmployeeAccount.objects.filter(
            employee=self.employee, is_active=True,
        ).exists()
        if not has_account:
            new = LifecycleStatus.RECORDED
        elif self.permissions_configured_at:
            new = LifecycleStatus.PERMISSIONS_SET
        else:
            new = LifecycleStatus.ACCOUNT_ACTIVE
        if new != self.status:
            self.status = new
            if save:
                self.save(update_fields=["status", "updated_at"])
        return self.status


class EmployeeAccount(models.Model):
    """طبقة IT: حساب الدخول. لا يوجد حساب قبل أن ينشئه IT، والموظف موجود قبله."""

    employee = models.OneToOneField(
        "employees.Employee", on_delete=models.CASCADE,
        related_name="account", db_column="employee_id",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="employee_account", db_column="user_id",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="employee_accounts_created",
        help_text="موظف IT الذي أنشأ الحساب",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "lifecycle_employee_account"
        verbose_name = "Employee account"
        verbose_name_plural = "Employee accounts"

    def __str__(self):
        return f"{self.employee} → {self.user}"


class EmployeePlantScope(models.Model):
    """طبقة الإدارة التشغيلية: قائمة مصانع الشخص، تُوسّع وتُضيّق لكل شخص."""

    SOURCE_DEFAULT = "default_sector"
    SOURCE_ASSIGNED = "department"
    SOURCE_CHOICES = [
        (SOURCE_DEFAULT, "افتراضي — كل مصانع القطاع"),
        (SOURCE_ASSIGNED, "مسندة من الإدارة"),
    ]

    employee = models.ForeignKey(
        "employees.Employee", on_delete=models.CASCADE,
        related_name="plant_scopes", db_column="employee_id",
    )
    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.CASCADE, related_name="employee_scopes",
    )
    source = models.CharField(
        max_length=20, choices=SOURCE_CHOICES, default=SOURCE_ASSIGNED,
    )
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="employee_plant_scopes_set",
    )
    set_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lifecycle_employee_plant_scope"
        unique_together = (("employee", "plant"),)
        verbose_name = "Employee plant scope"
        verbose_name_plural = "Employee plant scopes"

    def __str__(self):
        return f"{self.employee} — {self.plant}"


class EmployeeDayAssignment(models.Model):
    """طبقة الإدارة التشغيلية: يوم واحد لشخص واحد.

    الوردية حقل مستقل، وليست إعادة تسمية للإدارة، لأن الشخص ينتقل بين الورديات
    بدون أن يتغير انتماؤه. هذا السجل ليس جزءًا من الشجرة التنظيمية.
    """

    employee = models.ForeignKey(
        "employees.Employee", on_delete=models.CASCADE,
        related_name="day_assignments", db_column="employee_id",
    )
    work_date = models.DateField()
    shift_type = models.ForeignKey(
        "employees.ShiftType", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="day_assignments",
        help_text="وردية اليوم (أولى/ثانية/ثالثة/إجازة)",
    )
    shift_group = models.ForeignKey(
        "employees.ShiftGroup", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="day_assignments",
        help_text="مجموعة التدوير A/B/C/D إن كان دوّارًا",
    )
    work_area = models.CharField(
        max_length=120, blank=True, default="",
        help_text="ما يعمل عليه اليوم — وصف حر يكتبه القسم",
    )
    enters_results = models.BooleanField(
        default=True, help_text="هل يدخل نتائج اليوم",
    )
    notes = models.TextField(blank=True, default="")
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="day_assignments_set",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lifecycle_employee_day"
        unique_together = (("employee", "work_date"),)
        ordering = ["-work_date"]
        verbose_name = "Employee day assignment"
        verbose_name_plural = "Employee day assignments"

    def __str__(self):
        return f"{self.employee} — {self.work_date}"


class LifecyclePolicy(models.Model):
    """الحدود التي لم تُحسم بعد: تُخزّن كإعداد، ولا تُخمّن في الكود."""

    PLANT_SOURCE_CHOICES = [
        ("sector", "كل مصانع القطاع"),
        ("department", "مصانع الإدارة فقط"),
    ]

    singleton = models.BooleanField(default=True, unique=True, editable=False)
    plant_scope_source = models.CharField(
        max_length=20, choices=PLANT_SOURCE_CHOICES, default="sector",
        help_text="من أين تأتي القائمة الافتراضية لمصانع الشخص",
    )
    allow_plant_outside_sector = models.BooleanField(
        null=True, blank=True,
        help_text="هل يجوز للإدارة إسناد مصنع خارج مصانع قطاعها؟ فارغ = لم يُحسم بعد",
    )
    shift_change_group = models.ForeignKey(
        "auth.Group", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
        help_text="الدور المسموح له بتغيير وردية شخص — يُضبط بعد الإجابة، لا يُخمّن",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lifecycle_policy"
        verbose_name = "Employee lifecycle policy"
        verbose_name_plural = "Employee lifecycle policy"

    def __str__(self):
        return "Employee lifecycle policy"

    def save(self, *args, **kwargs):
        self.singleton = True
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(singleton=True)
        return obj

    @property
    def plant_boundary_is_open(self):
        return self.allow_plant_outside_sector is None
