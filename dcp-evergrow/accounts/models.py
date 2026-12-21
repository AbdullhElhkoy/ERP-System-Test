"""حسابات Dcp Evergrow — مستخدمين لوحدهم، مش مستخدمين الـERP."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """مستخدم التطبيق: لكل واحد دور في المصنع.

    الأدوار هي اللي بتحدد مين يدخل حدود المواصفة والأسباب والمستخدمين.
    """

    ROLE_MANAGER = "manager"
    ROLE_DEPARTMENT_HEAD = "department_head"
    ROLE_SHIFT_HEAD = "shift_head"
    ROLE_CHEMIST = "chemist"
    ROLE_SUPERVISOR = "supervisor"
    ROLE_SPECIALIST = "specialist"

    # الترتيب من الأخصائي للمدير: الأخصائي هو الافتراضي لأي حساب جديد
    ROLE_CHOICES = [
        (ROLE_SPECIALIST, "أخصائي"),
        (ROLE_SUPERVISOR, "مشرف"),
        (ROLE_CHEMIST, "كميائي"),
        (ROLE_SHIFT_HEAD, "رئيس وردية"),
        (ROLE_DEPARTMENT_HEAD, "رئيس قسم"),
        (ROLE_MANAGER, "مدير"),
    ]

    MANAGING_ROLES = (ROLE_MANAGER, ROLE_DEPARTMENT_HEAD)

    SHIFT_GROUP_CHOICES = [("A", "A"), ("B", "B"), ("C", "C"), ("D", "D")]

    role = models.CharField("الدور", max_length=20, choices=ROLE_CHOICES, default=ROLE_SPECIALIST)
    shift_group = models.CharField(
        "مجموعة الوردية", max_length=1, choices=SHIFT_GROUP_CHOICES, blank=True
    )

    class Meta:
        verbose_name = "مستخدم"
        verbose_name_plural = "المستخدمين"

    @property
    def role_label(self):
        return dict(self.ROLE_CHOICES).get(self.role, "")

    @property
    def can_manage(self):
        return bool(
            self.is_superuser or self.is_active and self.role in self.MANAGING_ROLES
        )
