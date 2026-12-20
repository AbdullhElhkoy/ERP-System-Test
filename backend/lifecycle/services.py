"""قراءة الطبقات الثلاث وحساب الصلاحيات منها — بدون شاشات.

الشاشات لم تُطلب بعد، فهذا الملف هو الواجهة الوحيدة: أي شاشة مستقبلية تنادي هذه
الدوال بدل أن تحسب الصلاحيات أو المصانع بنفسها.
"""

from django.db.models import Q

from plants.models import Plant
from plants.org_models import Sector

from .models import (
    EmployeeAccount,
    EmployeeDayAssignment,
    EmployeeLifecycle,
    EmployeePlantScope,
    EmployeeShiftAssignment,
    LifecyclePolicy,
)


# --------------------------------------------------------------- الطبقة الأولى
def structural_layer(employee):
    """ما تكتبه HR: القطاع، الإدارة، القسم، الوردية الأصلية.

    لا يعدّله أحد غير HR. القراءة من سجل HR والمنصب التنظيمي الموجودين.
    """
    profile = getattr(employee, "hr_profile", None)
    department = getattr(profile, "department", None)
    sector = getattr(department, "sector", None) if department else None
    position = None
    user_profile = None
    account = EmployeeAccount.objects.filter(employee=employee).select_related("user").first()
    if account:
        user_profile = getattr(account.user, "profile", None)
        position = getattr(user_profile, "org_position", None) if user_profile else None
    if position is not None:
        sector = sector or getattr(position, "department", None) and position.department.sector
    return {
        "sector": sector,
        "department": department or getattr(position, "department", None),
        "section": getattr(profile, "section", None) or getattr(position, "section", None),
        "job_title": getattr(profile, "job_title", None),
        "home_shift": getattr(profile, "shift", None),
        "position": position,
        "role": getattr(position, "role", None) if position else None,
    }


# --------------------------------------------------------------- الطبقة الثانية
def sector_plants(employee):
    """كل مصانع القطاع الذي يتبعه الموظف."""
    layer = structural_layer(employee)
    sector = layer["sector"]
    if sector is None:
        return Plant.objects.none()
    return Plant.objects.filter(Q(sectors=sector)).distinct()


def default_plants(employee):
    """القائمة الافتراضية: مصانع القطاع أو مصانع الإدارة، حسب الإعداد."""
    policy = LifecyclePolicy.get()
    if policy.plant_scope_source == "department":
        layer = structural_layer(employee)
        department = layer["department"]
        if department is None:
            return Plant.objects.none()
        return Plant.objects.filter(department_scopes__department=department).distinct()
    return sector_plants(employee)


def assigned_plants(employee):
    return Plant.objects.filter(
        employee_scopes__employee=employee
    ).distinct()


def plant_scope(employee):
    """المصانع التي يجوز لهذا الشخص العمل عليها الآن.

    ترجع (queryset, boundary_open). boundary_open=True معناها أن سؤال
    «هل يجوز إسناد مصنع خارج القطاع؟» ما زال مفتوحًا: الإسنادات الخارجية
    محفوظة في قاعدة البيانات لكنها غير مفعّلة حتى تأتي الإجابة.
    """
    policy = LifecyclePolicy.get()
    base = default_plants(employee)
    assigned = assigned_plants(employee)
    if policy.allow_plant_outside_sector is True:
        return (base | assigned).distinct(), False
    if policy.allow_plant_outside_sector is False:
        allowed = assigned.filter(pk__in=base.values("pk"))
        return (base | allowed).distinct(), False
    return base.distinct(), True


def outside_sector_assignments(employee):
    """إسنادات معلّقة على الإجابة: مصانع أُسندت وهي خارج القطاع."""
    base = default_plants(employee)
    return assigned_plants(employee).exclude(pk__in=base.values("pk"))


def set_plant_scope(employee, plants, by=None, replace=True):
    """تضيّق أو توسّع قائمة مصانع الشخص — من الإدارة، بدون IT."""
    plants = list(plants)
    if replace:
        EmployeePlantScope.objects.filter(employee=employee).delete()
    for plant in plants:
        EmployeePlantScope.objects.update_or_create(
            employee=employee, plant=plant,
            defaults={"source": EmployeePlantScope.SOURCE_ASSIGNED, "set_by": by},
        )
    return plant_scope(employee)[0]


def home_shift(employee):
    """الوردية الأساسية: يملكها HR وحده، وتُقرأ من سجل HR."""
    profile = getattr(employee, "hr_profile", None)
    return getattr(profile, "shift", None)


def shifts_on(employee, day):
    """كل ورديات الشخص في يوم معيّن: الأساسية + الإضافية التي تغطيه.

    يمكن أن يكون في أكثر من وردية في نفس اليوم (تغطية/عمل إضافي)، وهذا مقصود:
    النماذج والتوقيعات تحتاج أن تعرف من كان على أي وردية في أي يوم.
    """
    result = []
    home = home_shift(employee)
    if home is not None:
        result.append({"shift_type": home, "source": "home", "assignment": None})
    extra = EmployeeShiftAssignment.objects.filter(
        employee=employee, start_date__lte=day,
    ).filter(Q(end_date__isnull=True, start_date=day) | Q(end_date__gte=day)).select_related("shift_type", "shift_group")
    for assignment in extra:
        result.append({
            "shift_type": assignment.shift_type,
            "shift_group": assignment.shift_group,
            "source": assignment.kind,
            "assignment": assignment,
        })
    return result


def who_was_on_shift(shift_type, day):
    """من كان على وردية معيّنة في يوم معيّن — الأساسية أو الإضافية."""
    from employees.models import Employee

    home = Employee.objects.filter(hr_profile__shift=shift_type)
    extra = Employee.objects.filter(
        extra_shifts__shift_type=shift_type,
        extra_shifts__start_date__lte=day,
    ).filter(
        Q(extra_shifts__end_date__isnull=True, extra_shifts__start_date=day)
        | Q(extra_shifts__end_date__gte=day)
    )
    return (home | extra).distinct()


def operational_layer(employee, on_date):
    """ما تملكه الإدارة التشغيلية: ورديات اليوم الإضافية، المصانع، العمل، النتائج."""
    day = EmployeeDayAssignment.objects.filter(
        employee=employee, work_date=on_date,
    ).first()
    plants, boundary_open = plant_scope(employee)
    return {
        "home_shift": home_shift(employee),
        "shifts": shifts_on(employee, on_date),
        "day": day,
        "work_area": getattr(day, "work_area", ""),
        "enters_results": getattr(day, "enters_results", True),
        "plants": plants,
        "boundary_open": boundary_open,
    }


# ---------------------------------------------------------------- الطبقة الثالثة
def account_layer(employee):
    """الحساب: ملك IT وحده."""
    account = EmployeeAccount.objects.filter(employee=employee).select_related("user").first()
    return {
        "account": account,
        "user": getattr(account, "user", None),
        "is_active": bool(account and account.is_active),
        "created_by": getattr(account, "created_by", None),
        "created_at": getattr(account, "created_at", None),
    }


def lifecycle_state(employee):
    state, _ = EmployeeLifecycle.objects.get_or_create(employee=employee)
    state.sync_status()
    return state


def can_add_extra_shift(user):
    """الوردية الأساسية عند HR. الوردية الإضافية يضيفها القسم.

    الإعداد قابل للضبط: لو حُدد دور، فلا يضيف إلا من هو فيه. فارغ = أي موظف قسم.
    """
    policy = LifecyclePolicy.get()
    if policy.shift_change_group is None:
        return True
    if not user or not user.is_authenticated:
        return False
    return user.groups.filter(pk=policy.shift_change_group_id).exists()


# ------------------------------------------------------------------ الصلاحيات
def effective_permissions(employee):
    """الصلاحيات المشتقة: الوظيفة تحدد ما يفعل، وقائمة المصانع تحدد أين.

    لا تُخزَّن يدويًا: أي ترقية أو نقل أو تغيير مصانع يعيد حسابها.
    """
    from django.contrib.auth.models import Group

    layer = structural_layer(employee)
    role = layer["role"]
    job_title = layer["job_title"]
    permissions = set()
    # الصلاحيات تأتي من الدور الوظيفي كما هو مسجّل في الشجرة، ومن مجموعة
    # الحماية التي تحمل نفس اسم الدور (هكذا تُدار الأدوار في هذا النظام).
    role_names = [n for n in (getattr(role, "role_name", None), getattr(job_title, "name", None)) if n]
    if role_names:
        for group in Group.objects.filter(name__in=role_names):
            permissions.update(group.permissions.values_list("codename", flat=True))
    plants, boundary_open = plant_scope(employee)
    return {
        "permissions": permissions,
        "plants": plants,
        "boundary_open": boundary_open,
        "derived_from": {
            "job_title": getattr(layer["job_title"], "name", None),
            "role": getattr(role, "role_name", None),
            "department": getattr(layer["department"], "department_name", None),
            "sector": getattr(layer["sector"], "name", None),
        },
    }


def plants_for_query(employee):
    """تستخدمها الشاشات لتصفية كل استعلام على مصانع الشخص."""
    plants, _ = plant_scope(employee)
    return plants
