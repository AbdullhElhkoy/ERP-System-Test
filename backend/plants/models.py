from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .tenancy import CompanyScopedManager


class Plant(models.Model):
    """المصنع — تابع لشركة واحدة، وكل اللي بيحصل في النظام بيحصل جواه."""

    plant_id = models.AutoField(primary_key=True, db_column="plant_id")
    plant_name = models.CharField(
        max_length=50, unique=True, db_column="plant_name"
    )
    product_type = models.CharField(
        max_length=50, blank=True, db_column="product_type"
    )
    company = models.ForeignKey(
        "plants.Company", on_delete=models.PROTECT,
        related_name="plants", db_column="company_id",
        help_text="الشركة التي يتبعها المصنع — مفيش مصنع من غير شركة",
    )

    # المقفول على الشركة الحالية: كل شاشة، كل قائمة منسدلة، وكل تقرير بيشوف مصانع
    # الشركة اللي شغال عليها المستخدم بس. بره الطلبات بيرجّع الكل.
    objects = CompanyScopedManager()
    all_companies = models.Manager()

    class Meta:
        db_table = "plants"
        managed = False

    def __str__(self):
        return self.plant_name

    @property
    def company_name(self):
        return self.company.name if self.company_id else ""

class Department(models.Model):
    department_id = models.AutoField(primary_key=True, db_column="department_id")
    sector = models.ForeignKey(
        "plants.Sector", on_delete=models.PROTECT, null=True, blank=True,
        related_name="departments", db_column="sector_id",
        help_text="القطاع الذي تتبعه الإدارة — إدارة واحدة تحت قطاع واحد",
    )
    department_code = models.CharField(max_length=20, unique=True, db_column="department_code")
    department_name = models.CharField(max_length=50, unique=True, db_column="department_name")
    category = models.CharField(max_length=20, null=True, blank=True, db_column="category")
    parent_department = models.ForeignKey(
        "self", on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="sub_departments",
        db_column="parent_department_id",
    )

    class Meta:
        db_table = "departments"
        managed = False

    def __str__(self):
        return self.department_name


class Role(models.Model):
    role_id = models.AutoField(primary_key=True, db_column="role_id")
    role_name = models.CharField(max_length=50, unique=True, db_column="role_name")

    class Meta:
        db_table = "roles"
        managed = False

    def __str__(self):
        return self.role_name


class OrgPosition(models.Model):
    position_id = models.AutoField(primary_key=True, db_column="position_id")
    entity_type = models.CharField(max_length=10, db_column="entity_type")
    plant = models.ForeignKey(
        Plant, on_delete=models.DO_NOTHING, db_column="plant_id",
        null=True, blank=True, related_name="positions"
    )
    department = models.ForeignKey(
        Department, on_delete=models.DO_NOTHING, db_column="department_id",
        null=True, blank=True, related_name="positions"
    )
    section = models.ForeignKey(
        "plants.Section", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="positions", db_column="section_id",
    )
    position_level = models.ForeignKey(
        "plants.PositionLevel", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="positions", db_column="position_level_id",
    )
    role = models.ForeignKey(
        Role, on_delete=models.DO_NOTHING, db_column="role_id",
        related_name="positions"
    )
    hierarchy_level = models.IntegerField(
        db_column="hierarchy_level",
        validators=[MinValueValidator(0), MaxValueValidator(10)],
    )

    class Meta:
        db_table = "org_positions"
        managed = False

    def __str__(self):
        target = self.plant.plant_name if self.plant else (
            self.department.department_name if self.department else "—"
        )
        return f"{target} - {self.role.role_name}"


class DepartmentPlantScope(models.Model):
    """
    ربط الإدارات المركزية بالمصانع اللي بتخدمها (إدارة واحدة ممكن تخدم أكتر من مصنع)
    """
    id = models.AutoField(primary_key=True, db_column="id")
    department = models.ForeignKey(
        Department, on_delete=models.CASCADE, db_column="department_id",
        related_name="plant_scopes"
    )
    plant = models.ForeignKey(
        Plant, on_delete=models.CASCADE, db_column="plant_id",
        related_name="department_scopes"
    )

    class Meta:
        db_table = "department_plant_scope"
        managed = False
        unique_together = (("department", "plant"),)

    def __str__(self):
        return f"{self.department.department_name} → {self.plant.plant_name}"


class OrgPositionDepartmentScope(models.Model):
    """
    ربط منصب واحد (زي Deputy CEO) بأكتر من إدارة/قطاع في نفس الوقت
    """
    id = models.AutoField(primary_key=True, db_column="id")
    position = models.ForeignKey(
        OrgPosition, on_delete=models.CASCADE, db_column="position_id",
        related_name="department_scopes"
    )
    department = models.ForeignKey(
        Department, on_delete=models.CASCADE, db_column="department_id",
        related_name="position_scopes"
    )

    class Meta:
        db_table = "org_position_department_scope"
        managed = False
        unique_together = (("position", "department"),)

    def __str__(self):
        return f"{self.position} → {self.department.department_name}"

from .org_models import (  # noqa: E402,F401  (الهيكل التنظيمي)
    Company, SectorKind, Sector, Section, JobTitle, JobGrade, PositionLevel, OrgPositionPlantScope,
)
