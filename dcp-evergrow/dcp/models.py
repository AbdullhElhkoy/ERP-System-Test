"""Dcp Evergrow — نموذج البيانات.

كل رقم بجزة هو سجل واحد بحالة واحدة. البجزة بتتولد في تقرير مصنع DCP،
والرقم لازم يكون موجود هنا قبل أي حركة عليه.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


# ---------------------------------------------------------------------------
# الخواص
# ---------------------------------------------------------------------------

PROPERTIES = [
    ("MC", "M.C", "%"),
    ("P2O5", "P2O5", "%"),
    ("F", "F", "ppm"),
    ("CL", "Cl", "%"),
    ("BD", "B.D", ""),
    ("CA", "Ca", "%"),
]

PROPERTY_CODES = [code for code, _label, _unit in PROPERTIES]

PROPERTY_LABELS = {code: label for code, label, _unit in PROPERTIES}
PROPERTY_UNITS = {code: unit for code, _label, unit in PROPERTIES}


# ---------------------------------------------------------------------------
# التصنيفات
# ---------------------------------------------------------------------------

CLASS_CHOICES = [
    ("G", "G"),
    ("Y", "Y"),
    ("GY", "G+Y"),
    ("B", "B"),
    ("W", "W"),
    ("R", "R"),
]

CLASS_LABELS = dict(CLASS_CHOICES)

# التصنيف ← التسويق. المطابق (Exp) = G و Y و G+Y و B. المحلي (DOM) = W.
# غير المطابق (NC) = R. نسبة المطابقة هي نسبة التصدير.
DISPOSITION = {
    "G": "EXP",
    "Y": "EXP",
    "GY": "EXP",
    "B": "EXP",
    "W": "DOM",
    "R": "NC",
}

DISPOSITION_LABELS = {
    "EXP": _("مطابق — تصدير"),
    "DOM": _("محلي"),
    "NC": _("غير مطابق"),
}

SILO_CHOICES = [
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("S", "S"),
]

SHIFT_CHOICES = [
    (1, _("أولى")),
    (2, _("ثانية")),
    (3, _("ثالثة")),
]

SHIFT_GROUP_CHOICES = [
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("D", "D"),
]

PHYSICAL_CAUSE_KINDS = ("PHYS",)


class Cycle(models.Model):
    """دورة الترقيم: 1C و 2C ... كل 10 آلاف طن على المصنع كله."""

    number = models.PositiveIntegerField(unique=True)
    started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return self.code

    @property
    def code(self):
        return f"{self.number}C"

    @classmethod
    def get_or_create_number(cls, number):
        cycle, _created = cls.objects.get_or_create(number=number)
        return cycle

    @classmethod
    def default(cls):
        return cls.objects.order_by("number").first() or cls.get_or_create_number(1)


class SpecLimit(models.Model):
    """حدود المواصفة، بتاريخ سريان. القديم مايتكتبش فوقه.

    أي تحليل بيستخدم الحدود السارية على تاريخ العينة نفسها.
    """

    property = models.CharField(max_length=8, choices=[(c, l) for c, l, _u in PROPERTIES])
    min_value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    max_value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    effective_from = models.DateField()
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_spec_limits",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["property", "-effective_from"]
        unique_together = (("property", "effective_from"),)

    def __str__(self):
        return f"{self.property} من {self.effective_from}"

    @classmethod
    def for_date(cls, property_code, on_date):
        if on_date is None:
            return None
        return (
            cls.objects.filter(property=property_code, effective_from__lte=on_date)
            .order_by("-effective_from")
            .first()
        )

    @classmethod
    def limits_for_date(cls, on_date):
        limits = {}
        for code in PROPERTY_CODES:
            limit = cls.for_date(code, on_date)
            if limit is not None:
                limits[code] = limit
        return limits


class Reason(models.Model):
    """أسباب R-C و W-C، والأسباب الفيزيائية (IM / OVER / COLOR).

    رئيس القسم هو اللي بيحدّث القايمة.
    """

    KIND_R = "R"
    KIND_W = "W"
    KIND_PHYS = "PHYS"
    KIND_CHOICES = [
        (KIND_R, _("سبب الأحمر (R-C)")),
        (KIND_W, _("سبب الأبيض (W-C)")),
        (KIND_PHYS, _("سبب فيزيائي")),
    ]

    kind = models.CharField(max_length=4, choices=KIND_CHOICES)
    code = models.CharField(max_length=40)
    label = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "code"]
        unique_together = (("kind", "code"),)

    def __str__(self):
        return self.code


class DcpReport(models.Model):
    """تقرير مصنع DCP — C-1-10. البجزة بتتولد هنا."""

    date = models.DateField()
    shift_no = models.PositiveSmallIntegerField(choices=SHIFT_CHOICES)
    shift_group = models.CharField(max_length=1, choices=SHIFT_GROUP_CHOICES)
    cycle_day = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="اليوم داخل دورة الثمانية أيام"
    )
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-shift_no", "shift_group"]
        unique_together = (("date", "shift_no", "shift_group"),)

    def __str__(self):
        return f"{self.code} — {self.date}"

    @property
    def code(self):
        return f"{self.shift_group}-{self.shift_no}"

    @property
    def shift_label(self):
        return dict(SHIFT_CHOICES).get(self.shift_no, "")

    @property
    def bags_count(self):
        return self.bags.count()

    @property
    def tons(self):
        total = self.bags.aggregate(models.Sum("weight_kg"))["weight_kg__sum"]
        return Decimal(total or 0) / Decimal(1000)


class Batch(models.Model):
    """باتش إنتاج داخل الوردية (TYPE و Q في تقرير المصنع)."""

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="batches")
    code = models.CharField(max_length=40)
    batch_type = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["report", "code"]
        unique_together = (("report", "code"),)

    def __str__(self):
        return self.code


class SampleGroup(models.Model):
    """العينة الممثلة: مجموعة بجزات بكود واحد، بتحاليلها.

    العينة الممثلة بتتحسب كعينة واحدة، مش بتتكرر على كل بجزة.
    """

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="groups")
    cycle = models.ForeignKey(Cycle, on_delete=models.PROTECT, related_name="groups")
    code = models.CharField(max_length=140)
    default_silo = models.CharField(max_length=1, choices=SILO_CHOICES)
    mc = models.DecimalField("M.C %", max_digits=14, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField("P2O5 %", max_digits=14, decimal_places=4, null=True, blank=True)
    f_ppm = models.DecimalField("F ppm", max_digits=14, decimal_places=4, null=True, blank=True)
    cl = models.DecimalField("Cl %", max_digits=14, decimal_places=4, null=True, blank=True)
    bd = models.DecimalField("B.D", max_digits=14, decimal_places=4, null=True, blank=True)
    ca = models.DecimalField("Ca %", max_digits=14, decimal_places=4, null=True, blank=True)
    classification = models.CharField(max_length=3, choices=CLASS_CHOICES, blank=True)
    rc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups_rc"
    )
    wc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups_wc"
    )
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["report", "id"]

    def __str__(self):
        return self.code

    @property
    def values(self):
        return {
            "MC": self.mc,
            "P2O5": self.p2o5,
            "F": self.f_ppm,
            "CL": self.cl,
            "BD": self.bd,
            "CA": self.ca,
        }

    @property
    def disposition(self):
        return DISPOSITION.get(self.classification, "")


class Bag(models.Model):
    """البجزة: سجل واحد، بحالة واحدة، وبتنتمي لدورة ورقم وسايلو."""

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="bags")
    group = models.ForeignKey(
        SampleGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags"
    )
    cycle = models.ForeignKey(Cycle, on_delete=models.PROTECT, related_name="bags")
    number = models.PositiveIntegerField()
    silo = models.CharField(max_length=1, choices=SILO_CHOICES)
    weight_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1000"))
    batch = models.ForeignKey(
        Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags"
    )
    height_cm = models.DecimalField(
        max_digits=6, decimal_places=1, null=True, blank=True,
        help_text="ارتفاع القفير بالسنتيمتر — بيحكم G أو Y لما P2O5 يعدي 40.5",
    )
    physical_cause = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_physical"
    )
    classification_override = models.CharField(
        max_length=3, choices=CLASS_CHOICES, blank=True,
        help_text="لو الطبيعة (IM / OVER / COLOR) هي اللي حكمت مش الكيمياء",
    )
    classification = models.CharField(max_length=3, choices=CLASS_CHOICES, blank=True)
    rc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_rc"
    )
    wc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_wc"
    )
    is_im = models.BooleanField("I.M", default=False)
    is_test = models.BooleanField("بجزة اختبار", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["cycle__number", "number"]
        # التعارض على الدورة والرقم بس — السايلو جزء من الهوية مش من الفحص
        unique_together = (("cycle", "number"),)
        indexes = [models.Index(fields=["report", "silo"])]

    def __str__(self):
        return f"{self.silo} {self.number}"

    @property
    def label(self):
        return f"{self.silo} {self.number}"

    @property
    def disposition(self):
        return DISPOSITION.get(self.classification, "")

    @property
    def is_conforming(self):
        return self.disposition == "EXP"

    def clean_classification(self):
        """يحسب التصنيف من الكيمياء، مع مراعاة الطبيعة اللي اختارها الشخص."""
        from dcp.classification import classify_bag

        return classify_bag(self)
