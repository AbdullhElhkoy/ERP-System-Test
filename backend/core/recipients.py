"""مين يستلم إشعار المرحلة: من الصلاحيات (الأدوار) ومن الإسنااد الإداري والمصانع.

مفيش قائمة أسماء ثابتة هنا. المستخدمون بيتحسبوا من:
- صلاحية المرحلة (الدور اللي بيفتح شاشتها)،
- الإدارة المسندة للمرحلة في StageDepartment (لو اتسندت)،
- نطاق مصانع المستخدم من سجل الموظف (lifecycle).

ولو المرحلة مش مسندة ولا في حد عنده صلاحيتها، الدالة بترجّع قائمة فاضية
والإشعار بيتسجل «غير مسند» بدل ما يختفي.
"""

from django.contrib.auth import get_user_model
from django.db.models import Q

from lifecycle.models import EmployeeAccount
from lifecycle.services import plant_scope

from .models import StageDepartment
from .stages import STAGES


def department_for_stage(key, plant=None):
    """الإدارة المسؤولة عن المرحلة في المصنع ده (أو الإدارة العامة لو مفيش تخصيص)."""
    rows = StageDepartment.objects.filter(stage_key=key).select_related("department")
    if plant is not None:
        row = rows.filter(plant=plant).first()
        if row is not None:
            return row.department
    row = rows.filter(plant__isnull=True).first()
    return row.department if row is not None else None


def _permission_holders(perm):
    if not perm or "." not in perm:
        return get_user_model().objects.none()
    app_label, codename = perm.split(".", 1)
    User = get_user_model()
    return User.objects.filter(is_active=True, is_superuser=False).filter(
        Q(user_permissions__codename=codename,
          user_permissions__content_type__app_label=app_label)
        | Q(groups__permissions__codename=codename,
            groups__permissions__content_type__app_label=app_label)
    ).distinct()


def _department_members(department):
    if department is None:
        return get_user_model().objects.none()
    User = get_user_model()
    return User.objects.filter(is_active=True, is_superuser=False).filter(
        Q(profile__org_position__department=department)
        | Q(profile__org_position__department_scopes__department=department)
    ).distinct()


def _plants_of(user):
    """مصانع المستخدم من سجل الموظف؛ None معناها إن مفيش ربط موظف فلا نضيّق."""
    account = (
        EmployeeAccount.objects.filter(user=user, is_active=True)
        .select_related("employee").first()
    )
    if account is None:
        return None
    return plant_scope(account.employee)


def resolve(key, plant=None):
    """(users, department, assigned) — المسؤولون عن المرحلة دي في المصنع ده."""
    if key not in STAGES:
        return [], None, False
    department = department_for_stage(key, plant)
    users = _permission_holders(STAGES[key]["perm"]) | _department_members(department)
    users = list(users.select_related("profile"))

    if plant is not None:
        scoped = []
        for user in users:
            plants = _plants_of(user)
            if plants is None or plants.filter(pk=plant.pk).exists():
                scoped.append(user)
        users = scoped

    return users, department, bool(users)
