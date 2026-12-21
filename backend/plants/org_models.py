"""الهيكل التنظيمي: قطاع ← إدارة ← قسم ← موظف."""

from django.db import models


class Company(models.Model):
    """الشركة — أعلى مستوى في النظام، وكل قطاع ومصنع تابع لها."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    logo_wide = models.FileField(
        upload_to="company_logos/", blank=True, default="",
        help_text="شعار عريض للهيدر والمطبوعات (PNG شفاف)",
    )
    logo_mark = models.FileField(
        upload_to="company_logos/", blank=True, default="",
        help_text="شعار رأسي/علامة للدخول والأيقونة",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "org_companies"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return f"/company/{self.pk}/"

    @property
    def plant_count(self):
        return self.plants.count()

    @property
    def initial(self):
        """حرف واحد للشعار المؤقت لما الشركة ما رفعتش لوجو."""
        return (self.name or "؟").strip()[:1]


class SectorKind(models.Model):
    """نوع القطاع: إنتاج، جودة، معمل، مخازن، موارد بشرية … يضيفه المستخدم."""

    name = models.CharField(max_length=60, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "org_sector_kinds"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Sector(models.Model):
    company = models.ForeignKey(
        Company, on_delete=models.PROTECT, null=True, blank=True, related_name="sectors",
        help_text="الشركة التي يتبعها القطاع",
    )
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    kind = models.ForeignKey(SectorKind, on_delete=models.PROTECT, related_name="sectors", null=True, blank=True)
    plants = models.ManyToManyField("plants.Plant", related_name="sectors", blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "org_sectors"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Section(models.Model):
    """القسم — تحت الإدارة، والموظف بيقعد فيه."""

    department = models.ForeignKey(
        "plants.Department", on_delete=models.CASCADE, related_name="sections", db_column="department_id"
    )
    code = models.CharField(max_length=20, blank=True, default="")
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "org_sections"
        ordering = ["department_id", "name"]

    def __str__(self):
        return self.name


class JobTitle(models.Model):
    """المسمى الوظيفي كما يضيفه HR: مهندس جودة، رئيس قسم …"""

    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "org_job_titles"
        ordering = ["name"]

    def __str__(self):
        return self.name


class JobGrade(models.Model):
    """الدرجة: فني، عامل، مهندس، أخصائي …"""

    name = models.CharField(max_length=60, unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "org_job_grades"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class PositionLevel(models.Model):
    """مستوى القيادة: رئيس قسم، مدير، رئيس قطاع."""

    name = models.CharField(max_length=60, unique=True)
    rank = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "org_position_levels"
        ordering = ["rank", "name"]

    def __str__(self):
        return self.name


class OrgPositionPlantScope(models.Model):
    """تضييق نطاق منصب على مجموعة مصانع أقل من مصانع قطاعه."""

    position = models.ForeignKey(
        "plants.OrgPosition", on_delete=models.CASCADE, related_name="plant_scopes", db_column="position_id"
    )
    plant = models.ForeignKey("plants.Plant", on_delete=models.CASCADE, related_name="position_scopes")

    class Meta:
        db_table = "org_position_plant_scope"
        unique_together = (("position", "plant"),)
