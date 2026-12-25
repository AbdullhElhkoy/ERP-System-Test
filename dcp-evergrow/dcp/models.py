"""Dcp Evergrow — نموذج البيانات.

كل رقم بجزة هو سجل واحد بحالة واحدة. البجزة بتتولد في تقرير مصنع DCP،
والرقم لازم يكون موجود هنا قبل أي حركة عليه.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone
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
        """رقم الدورة رقم بس — من غير حرف C، زي ما بيتكتب في الشيت."""
        return str(self.number)

    @classmethod
    def get_or_create_number(cls, number):
        cycle, _created = cls.objects.get_or_create(number=number)
        return cycle

    @classmethod
    def default(cls):
        return cls.objects.order_by("number").first() or cls.get_or_create_number(1)


class CNumberSettings(models.Model):
    """إعداد ترقيم رقم C: رقم واحد لكل المصنع، ثابت لكل 10 آلاف طن، ويزيد واحد لوحده.

    الرقم بيتحفظ على البجزة وقت التسجيل (Bag.c_number)، فالبجزات القديمة
    بتفضل برقمها اللي اتسجلت بيه.
    """

    start_number = models.PositiveIntegerField(
        default=1, help_text="الرقم اللي الترقيم بدأ منه — بيتظبط وقت التشغيل"
    )
    current_number = models.PositiveIntegerField(default=12, help_text="الرقم الحالي")
    tons_per_step = models.PositiveIntegerField(
        default=10000, help_text="كل كام طن يزيد الرقم واحد"
    )
    tons_counted = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0"),
        help_text="الطنانة المتراكمة جوه الخطوة الحالية",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "إعداد ترقيم رقم C"

    def __str__(self):
        return f"{self.current_number}C"

    @property
    def code(self):
        return f"{self.current_number}C"

    @classmethod
    def load(cls):
        obj = cls.objects.order_by("pk").first()
        if obj is None:
            obj = cls.objects.create()
        return obj

    def add_tons(self, tons):
        """يضيف طنانة الإنتاج الجديد، ويقدّم الرقم لكل خطوة 10 آلاف طن.

        لو الرقم اتغيّر يدوي على شاشة الإدخال، بنمشي عليه هو وبنكمل منه.
        """
        from decimal import Decimal as _D

        tons = _D(str(tons or 0))
        step = self.tons_per_step or 10000
        self.tons_counted = (self.tons_counted or _D("0")) + tons
        while self.tons_counted >= step:
            self.tons_counted -= step
            self.current_number += 1
        self.save(update_fields=["tons_counted", "current_number", "updated_at"])
        return self.current_number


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


class SpecSheet(models.Model):
    """صورة المواصفة اللي بتتعرض في أول صفحة المواصفة.

    محفوظة في قاعدة البيانات عشان تفضل موجودة بعد أي نشر، والمدير بس بيغيّرها.
    """

    image = models.BinaryField()
    content_type = models.CharField(max_length=80, default="image/png")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_spec_sheets",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    @classmethod
    def latest(cls):
        return cls.objects.order_by("-updated_at").first()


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


def _stamp(moment):
    """تاريخ ووقت بساعة 12 مع AM/PM: 21/12/2026 9:26 PM."""
    local = timezone.localtime(moment)
    return f"{local:%d/%m/%Y} {local.strftime('%-I:%M %p')}"


class NoteEdit(models.Model):
    """سجل تعديلات الملاحظة الكيميائية: مين عدّلها وإمتى، والقيمة قبل وبعد.

    الملاحظة الكيميائية بتتقفل بعد الحفظ، ورئيس القسم بس اللي بيعدّلها،
    وكل تعديل بيسيب سطر ظاهر جنب الملاحظة في كل الشاشات والطباعة والإكسل.
    """

    group = models.ForeignKey(
        "SampleGroup", on_delete=models.CASCADE, related_name="note_edits"
    )
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_note_edits",
    )
    edited_at = models.DateTimeField(auto_now_add=True)
    old_value = models.CharField(max_length=200, blank=True)
    new_value = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-edited_at", "-id"]
        verbose_name = "تعديل ملاحظة كيميائية"
        verbose_name_plural = "تعديلات الملاحظة الكيميائية"

    def __str__(self):
        return f"{self.group_id} · {_stamp(self.edited_at)}"

    @property
    def who(self):
        user = self.edited_by
        if user is None:
            return "مستخدم محذوف"
        return user.get_full_name() or user.get_username()

    @property
    def line(self):
        """السطر اللي بيظهر جنب الملاحظة: «تم التعديل من خلال … — التاريخ». """
        return f"تم التعديل من خلال {self.who} — {_stamp(self.edited_at)}"


class ChemistryEdit(models.Model):
    """سطر في السجل لكل تحليل بيتغيّر بعد الحفظ: البارامتر، مين عدّله، إمتى، والقيمة قبل وبعد."""

    group = models.ForeignKey(
        "SampleGroup", on_delete=models.CASCADE, related_name="chem_edits"
    )
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_chem_edits",
    )
    edited_at = models.DateTimeField(auto_now_add=True)
    bag = models.ForeignKey(
        "Bag", null=True, blank=True, on_delete=models.CASCADE, related_name="chem_edits"
    )
    param = models.CharField(max_length=12)
    old_value = models.CharField(max_length=40, blank=True)
    new_value = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["-edited_at", "-id"]
        verbose_name = "تعديل تحليل عينة"
        verbose_name_plural = "تعديلات تحاليل العينات"

    def __str__(self):
        return f"{self.group_id} · {self.param} · {_stamp(self.edited_at)}"

    @property
    def who(self):
        user = self.edited_by
        if user is None:
            return "مستخدم محذوف"
        return user.get_full_name() or user.get_username()

    @property
    def line(self):
        """السطر اللي بيتكتب في الملاحظات: «تم التعديل لـ MC من خلال … — التاريخ»."""
        return f"تم التعديل لـ {self.param} من خلال {self.who} — {_stamp(self.edited_at)}"

    @property
    def was(self):
        """القيمة القديمة — عشان القارئ يشوف كانت كام."""
        return f"كانت {self.old_value or '—'} وبقت {self.new_value or '—'}"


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
    im_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                               help_text="علامة IM: W أو R")
    over_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                 help_text="علامة OVER: W أو R")
    color_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                  help_text="علامة COLOR: W أو R")
    rc_codes = models.CharField(
        max_length=60, blank=True,
        help_text="أسباب R-C المحسوبة من الكيمياء، متوصلة بـ + (زي M.C+P2O5)",
    )
    wc_codes = models.CharField(
        max_length=60, blank=True,
        help_text="أسباب W-C المحسوبة من الكيمياء، متوصلة بـ +",
    )
    rc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups_rc"
    )
    wc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups_wc"
    )
    # ملاحظة المعمل: اللي بتتكتب وقت التحليل (العمود القديم note، والقيم القديمة فضلت فيه).
    note = models.CharField(max_length=200, blank=True)
    # ملاحظة مفتوحة: نص حر طويل، منفصل عن ملاحظة المعمل.
    open_note = models.TextField(blank=True, default="")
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
    # تحاليل البجزة نفسها (اختياري): لو فاضية، البجزة بتاخد تحاليل عينتها.
    mc = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    f_ppm = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    cl = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    bd = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    ca = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)

    """البجزة: سجل واحد، بحالة واحدة، وبتنتمي لدورة ورقم وسايلو."""

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="bags")
    group = models.ForeignKey(
        SampleGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags"
    )
    cycle = models.ForeignKey(Cycle, on_delete=models.PROTECT, related_name="bags")
    number = models.PositiveIntegerField()
    c_number = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="رقم C وقت تسجيل البجزة — بيتحفظ عليها ومش بيتغيّر بعد كده",
    )
    silo = models.CharField(max_length=1, choices=SILO_CHOICES)
    weight_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1000"))
    batch = models.ForeignKey(
        Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags"
    )
    height_cm = models.DecimalField(
        max_digits=6, decimal_places=1, null=True, blank=True,
        help_text="ارتفاع القفير بالسنتيمتر — بيحكم G أو Y لما P2O5 يعدي 40.5",
    )
    height_pick = models.CharField(
        max_length=1, blank=True, choices=[("Y", "Y"), ("G", "G")],
        help_text="G أو Y — بيتسجل بس لما التحليل يطلع أصفر أو أخضر",
    )
    physical_cause = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_physical"
    )
    classification_override = models.CharField(
        max_length=3, choices=CLASS_CHOICES, blank=True,
        help_text="لو الطبيعة (IM / OVER / COLOR) هي اللي حكمت مش الكيمياء",
    )
    classification = models.CharField(max_length=3, choices=CLASS_CHOICES, blank=True)
    im_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                               help_text="علامة IM: W أو R")
    over_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                 help_text="علامة OVER: W أو R")
    color_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                  help_text="علامة COLOR: W أو R")
    rc_codes = models.CharField(max_length=60, blank=True, help_text="أسباب R-C من الكيمياء")
    wc_codes = models.CharField(max_length=60, blank=True, help_text="أسباب W-C من الكيمياء")
    rc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_rc"
    )
    wc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_wc"
    )
    open_note = models.TextField(
        blank=True, default="", help_text="ملاحظات أخرى على البجزة نفسها",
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
    def values(self):
        """تحاليل البجزة: قيمها هي لو اتكتبت، وإلا تحاليل عينتها."""
        group = self.group.values if self.group is not None else {}
        return {
            "MC": self.mc if self.mc is not None else group.get("MC"),
            "P2O5": self.p2o5 if self.p2o5 is not None else group.get("P2O5"),
            "F": self.f_ppm if self.f_ppm is not None else group.get("F"),
            "CL": self.cl if self.cl is not None else group.get("CL"),
            "BD": self.bd if self.bd is not None else group.get("BD"),
            "CA": self.ca if self.ca is not None else group.get("CA"),
        }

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


# ---------------------------------------------------------------------------
# التحميل والتجهيز والتسليم والشكاير
# ---------------------------------------------------------------------------

LOADING_TYPES = [
    ("EXPORT", _("تصدير")),
    ("DOMESTIC", _("محلي")),
]

# التسليم لمخزن واحد بس — مفيش مخازن مصانع تانية.
DELIVERY_DESTINATIONS = [
    ("STORE", _("المخزن")),
]


class PackingBatch(models.Model):
    """لستة الباتش: رئيس القسم بيسجلها، وشيت تعبئة الشكاير بيختار منها.

    القايمة بتبدأ فاضية. وطول ما هي فاضية عمود الباتش في الشيت بيفضل كتابة حرة،
    وأول ما يبقى فيها أسماء الشيت بيختار منها بس.
    """

    BATCH_KIND_LOCAL = "local"
    BATCH_KIND_EXPORT = "export"
    BATCH_KIND_CHOICES = [
        (BATCH_KIND_LOCAL, _("محلي")),
        (BATCH_KIND_EXPORT, _("تصدير")),
    ]

    name = models.CharField(_("الباتش"), max_length=40)
    number = models.CharField(_("الرقم"), max_length=20, blank=True, default="")
    kind = models.CharField(
        _("النوع"), max_length=10, choices=BATCH_KIND_CHOICES, blank=True, default="",
        help_text=_("محلي ولا تصدير — بيتحدد وقت الإضافة."),
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_packing_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "number"]
        verbose_name = _("باتش")
        verbose_name_plural = _("لستة الباتش")
        # الاسم ممكن يتكرر — الرقم هو اللي بيفرّق، والكود الكامل (اسم + رقم) هو اللي متكررش.
        constraints = [
            models.UniqueConstraint(fields=["name", "number"], name="dcp_packingbatch_code_unique"),
        ]

    @property
    def code(self):
        """الكود الكامل اللي بيتخزن على الطن وبيظهر في القوايم: البادئة + الرقم ملزوقين.

        «OV W 1» + «1126» = «OV W 11126»، ونفس البادئة + «0127» = «OV W 10127».
        """
        return f"{self.name}{self.number}".strip()

    @classmethod
    def code_taken(cls, code, exclude_pk=None):
        """الكود ممكن يتكرر من تقسيم تاني (OV W 11 + 126)، فبنتأكد من الكود نفسه."""
        code = (code or "").strip()
        if not code:
            return False
        qs = cls.objects.all()
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        return any(batch.code == code for batch in qs)

    def __str__(self):
        return self.code


class PackingBoxNumbers(models.Model):
    """أرقام الخانة (محلي/تصدير): بتفضل مكانها في الخانة.

    الاسم بيتكتب مرة، وكل رقم في الخانة بيعمل كود لوحده: «OV W 1» + 1126 و0127
    = «OV W 11126» و«OV W 10127». وكل اسم جديد بعد كده بياخد أرقام الخانة زي ما هي.
    """

    kind = models.CharField(
        _("النوع"), max_length=10, unique=True, choices=PackingBatch.BATCH_KIND_CHOICES,
    )
    number_1 = models.CharField(_("الرقم الأول"), max_length=20, blank=True, default="")
    number_2 = models.CharField(_("الرقم التاني"), max_length=20, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("أرقام خانة الباتش")
        verbose_name_plural = _("أرقام خانات الباتش")

    def numbers(self):
        return [n for n in (self.number_1, self.number_2) if n]

    @classmethod
    def load(cls, kind):
        row, _created = cls.objects.get_or_create(kind=kind)
        return row

    def __str__(self):
        return f"{self.get_kind_display()}: {' '.join(self.numbers()) or '—'}"


class Country(models.Model):
    """قايمة الدول — رئيس القسم هو اللي بيحدّثها، والتحميل بيختار منها."""

    name = models.CharField(_("الدولة"), max_length=80, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("دولة")
        verbose_name_plural = _("الدول")

    def __str__(self):
        return self.name


class Customer(models.Model):
    """قايمة العملاء — رئيس القسم هو اللي بيحدّثها، والتحميل بيختار منها."""

    name = models.CharField(_("العميل"), max_length=120, unique=True)
    code = models.CharField(_("الكود"), max_length=40, blank=True)
    country = models.ForeignKey(
        Country, null=True, blank=True, on_delete=models.SET_NULL, related_name="customers"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("عميل")
        verbose_name_plural = _("العملاء")

    def __str__(self):
        return self.name


PREPARATION_SECTIONS = [
    ("bags_export", "بجزات التصدير"),
    ("sacks_export", "شكاير التصدير"),
    ("sacks_local", "شكاير المحلي"),
]


class Preparation(models.Model):
    """التجهيز: طن بيتجهّز لدفعة في إخطار، وباتش التعبئة مكتوب بإيد.

    البجزة بتتجهّز مرة واحدة بس (OneToOne)، وده اللي بيمنع تجهيزها في
    طلبية تانية. الدفعة (الإخطار + الـ PI) بتتسجل على نفس السطر.
    """

    bag = models.OneToOneField(
        Bag, on_delete=models.PROTECT, related_name="preparation", verbose_name=_("البجزة")
    )
    section = models.CharField(
        _("القسم"), max_length=14, choices=PREPARATION_SECTIONS, blank=True,
    )
    notification = models.ForeignKey(
        "SalesNotification", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="preparations", verbose_name=_("الإخطار"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="preparations", verbose_name=_("الدفعة"),
    )
    packing_batch = models.CharField(_("باتش التعبئة"), max_length=40)
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    prepared_at = models.DateTimeField(_("وقت التجهيز"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="preparations"
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_preparations",
    )

    class Meta:
        ordering = ["-prepared_at"]
        verbose_name = _("تجهيز")
        verbose_name_plural = _("التجهيز")

    def __str__(self):
        return f"{self.bag.label} — {self.packing_batch}"


class SackGroup(models.Model):
    """الشكاير: بجزة كبيرة بتتفتح شكاير ٢٥ كجم، وكل مجموعة شكاير ليها تصنيفها."""

    source_bag = models.ForeignKey(
        Bag, on_delete=models.PROTECT, related_name="sack_groups", verbose_name=_("البجزة الكبيرة")
    )
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    weight_per_sack_kg = models.DecimalField(
        _("وزن الشكارة كجم"), max_digits=8, decimal_places=2, default=Decimal("25")
    )
    packing_batch = models.CharField(_("باتش التعبئة"), max_length=40)
    classification = models.CharField(_("التصنيف"), max_length=3, choices=CLASS_CHOICES, blank=True)
    opened_at = models.DateTimeField(_("وقت الفتح"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="sack_groups"
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_sack_groups",
    )

    class Meta:
        ordering = ["-opened_at"]
        verbose_name = _("مجموعة شكاير")
        verbose_name_plural = _("الشكاير")

    def __str__(self):
        return f"{self.source_bag.label} — {self.sacks_count}"


class PackingSpec(models.Model):
    """مواصفة تعبئة الشكاير: قاعدة توليد الباتش والقواعد اللي بيشتغل بيها الموديول.

    كل الأدوار بتقراها، والمدير بس هو اللي بيغيّرها — زي صفحة المواصفة.
    """

    batch_rule = models.TextField(
        "قاعدة توليد رقم الباتش", blank=True, default="",
        help_text="شكل الرقم، وبيتولّد من إيه، وإمتى بيتغيّر أو بيتلغى.",
    )
    extra_rules = models.TextField(
        "قواعد إضافية للتعبئة", blank=True, default="",
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_packing_specs",
    )

    class Meta:
        verbose_name = "مواصفة تعبئة الشكاير"
        verbose_name_plural = "مواصفة تعبئة الشكاير"

    def __str__(self):
        return "مواصفة تعبئة الشكاير"

    @classmethod
    def current(cls):
        spec, _created = cls.objects.get_or_create(pk=1)
        return spec


LOADING_SECTIONS = [
    ("bags_export", "بجزات تصدير"),
    ("bags_local", "بجزات محلي"),
    ("sacks_export", "شكاير تصدير"),
    ("sacks_local", "شكاير محلي"),
]


class LoadingSlip(models.Model):
    """قائمة تحميل: الورقة اللي بتتطبع — التاريخ والوردية والبيانات المشتركة على الحاويات.

    أقسامها أربعة: بجزات تصدير، بجزات محلي، شكاير تصدير، شكاير محلي. التصدير
    بيتسجل بالكمية مع رقم الإخطار والـ PI، والمحلي بيتسجل بالباتش والعميل وقت
    التحميل. الحاويات تحت الورقة، وكل حاوية ليها أرقامها.
    """

    section = models.CharField(_("القسم"), max_length=14, choices=LOADING_SECTIONS)
    report = models.ForeignKey(
        "DcpReport", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loading_slips", verbose_name=_("الوردية"),
    )
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    notification = models.ForeignKey(
        "SalesNotification", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loading_slips", verbose_name=_("الإخطار"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loading_slips", verbose_name=_("الدفعة"),
    )
    product = models.CharField(_("الصنف"), max_length=40, default="DCP")
    country = models.CharField(_("الدولة"), max_length=60, blank=True)
    customer_name = models.CharField(_("العميل"), max_length=120, blank=True)
    dom_exp = models.CharField(_("DOM / EXP"), max_length=10, blank=True)
    packing = models.CharField(_("التعبئة"), max_length=40, blank=True)
    bn = models.CharField(_("B.N"), max_length=40, blank=True)
    net_wt = models.DecimalField(
        _("Net.WT"), max_digits=10, decimal_places=2, default=Decimal("0")
    )
    gross_wt = models.DecimalField(
        _("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    premission_no = models.CharField(_("Premission No"), max_length=40, blank=True)
    batch_no = models.CharField(_("الباتش"), max_length=40, blank=True)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_loading_slips",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("قائمة تحميل")
        verbose_name_plural = _("قائمة التحميلات")

    def __str__(self):
        return f"{self.get_section_display()} — {self.date:%d/%m/%Y}"

    @property
    def is_export(self):
        return self.section.endswith("_export")

    @property
    def is_sacks(self):
        return self.section.startswith("sacks")


class LoadingSlipLine(models.Model):
    """حاوية في قائمة التحميل: رقم الحاوية وأرقامها اللي في الخانة."""

    slip = models.ForeignKey(LoadingSlip, on_delete=models.CASCADE, related_name="containers")
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    bags_numbers = models.TextField(_("أرقام البجزات"), blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("حاوية")
        verbose_name_plural = _("الحاويات")

    def __str__(self):
        return self.container_no or "—"

    @property
    def numbers(self):
        return [part for part in (self.bags_numbers or "").replace("\n", " ").split() if part]


class Loading(models.Model):
    """التحميل: كل رقم موجود على البجزة بيتنقل هنا، والتحميل مجمّع بالتصنيف."""

    loaded_at = models.DateTimeField(_("وقت التحميل"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="loadings"
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.PROTECT, verbose_name=_("العميل")
    )
    country = models.ForeignKey(
        Country, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("الدولة")
    )
    loading_type = models.CharField(_("نوع التحميل"), max_length=10, choices=LOADING_TYPES)
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    classification = models.CharField(_("التصنيف"), max_length=3, choices=CLASS_CHOICES, blank=True)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_loadings",
    )

    class Meta:
        ordering = ["-loaded_at"]
        verbose_name = _("تحميل")
        verbose_name_plural = _("التحميل")

    def __str__(self):
        return f"{self.customer} — {self.loaded_at:%Y-%m-%d %H:%M}"

    @property
    def bags_count(self):
        return self.lines.count()

    @property
    def tons(self):
        total = sum(float(line.bag.weight_kg or 0) for line in self.lines.all())
        return Decimal(total) / Decimal(1000)


class LoadingLine(models.Model):
    """رقم بجزة محمّل. الرقم بيتقفل بعد التحميل ومايتحمّلش تاني."""

    loading = models.ForeignKey(Loading, on_delete=models.CASCADE, related_name="lines")
    bag = models.OneToOneField(
        Bag, on_delete=models.PROTECT, related_name="loading_line", verbose_name=_("البجزة")
    )

    class Meta:
        verbose_name = _("سطر تحميل")
        verbose_name_plural = _("سطور التحميل")

    def __str__(self):
        return self.bag.label


class Delivery(models.Model):
    """التسليم: الشكاير والبجزات الكبيرة بتتسلم، والكنسة كمية من غير أرقام."""

    delivered_at = models.DateTimeField(_("وقت التسليم"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="deliveries"
    )
    destination = models.CharField(
        _("جهة التسليم"), max_length=12, choices=DELIVERY_DESTINATIONS
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("العميل")
    )
    broom_kg = models.DecimalField(
        _("الكنسة كجم"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_deliveries",
    )

    class Meta:
        ordering = ["-delivered_at"]
        verbose_name = _("تسليم")
        verbose_name_plural = _("التسليمات")

    @property
    def destination_label(self):
        """المخزن واحد. أي تسليم قديم متسجل بجهة تانية بيتقري «المخزن» من غير ما السجل يتغيّر."""
        return dict(DELIVERY_DESTINATIONS).get(self.destination, _("المخزن"))

    def __str__(self):
        return f"{self.destination_label} — {self.delivered_at:%Y-%m-%d %H:%M}"

    @property
    def bags_count(self):
        return self.lines.count()


class DeliveryLine(models.Model):
    """سطر تسليم: بجزة كبيرة أو مجموعة شكاير.

    مجموعة الشكاير بتتسلّم مرة واحدة بس — القاعدة على مستوى قاعدة البيانات
    عشان أي مسار تسليم جديد يلتزم بيها، مش شاشة التسليم لوحدها.
    """

    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="lines")
    bag = models.ForeignKey(
        Bag, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_lines",
        verbose_name=_("البجزة"),
    )
    sack_group = models.ForeignKey(
        SackGroup, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_lines",
        verbose_name=_("مجموعة الشكاير"),
    )

    class Meta:
        verbose_name = _("سطر تسليم")
        verbose_name_plural = _("سطور التسليم")
        constraints = [
            models.UniqueConstraint(
                fields=["sack_group"],
                condition=models.Q(sack_group__isnull=False),
                name="dcp_delivery_line_one_per_sack_group",
            ),
        ]

    def __str__(self):
        return str(self.bag or self.sack_group)


RETURN_KINDS = [
    ("bag", "بجزة"),
    ("sack", "طن شكاير"),
]


class WarehouseReturn(models.Model):
    """مرتجع من المخزن: بيلغي تسليم سطر واحد ويرجّع الكمية مكانها.

    السطر بيتشال من التسليم، والمرتجع بيحفظ صورة منه (رقم الطن ورقم C
    والباتش والكمية) عشان يطبع ويتقري في سجل النشاط بعد ما التسليم يتلغي.
    """

    returned_at = models.DateTimeField(_("وقت المرتجع"), auto_now_add=True)
    kind = models.CharField(_("النوع"), max_length=6, choices=RETURN_KINDS)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="warehouse_returns"
    )
    delivery_at = models.DateTimeField(_("وقت التسليم الأصلي"))
    ton_number = models.PositiveIntegerField(_("رقم الطن"))
    c_number = models.CharField(_("رقم C"), max_length=8, blank=True)
    batch = models.CharField(_("الباتش"), max_length=40, blank=True)
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    weight_per_sack_kg = models.DecimalField(
        _("وزن الشيكارة كجم"), max_digits=8, decimal_places=2, default=Decimal("25")
    )
    bag = models.ForeignKey(
        Bag, null=True, blank=True, on_delete=models.PROTECT,
        related_name="warehouse_returns", verbose_name=_("البجزة"),
    )
    sack_group = models.ForeignKey(
        SackGroup, null=True, blank=True, on_delete=models.PROTECT,
        related_name="warehouse_returns", verbose_name=_("مجموعة الشكاير"),
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    batch_key = models.CharField(
        _("مجموعة المرتجع"), max_length=32, blank=True,
        help_text="المرتجع الجماعي بيتسجل بمفتاح واحد عشان يظهر حركة واحدة في سجل النشاط",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_warehouse_returns",
    )

    class Meta:
        ordering = ["-returned_at"]
        verbose_name = _("مرتجع من المخزن")
        verbose_name_plural = _("مرتجعات المخزن")

    @property
    def tons(self):
        """طن شكاير = عدد الشكاير × وزن الشيكارة ÷ ١٠٠٠ (المخزّن فضل عدد)."""
        value = Decimal(self.sacks_count or 0) * Decimal(self.weight_per_sack_kg or 25) / Decimal("1000")
        text = format(value.normalize(), "f")
        return text.rstrip("0").rstrip(".") if "." in text else text

    def __str__(self):
        return f"{self.get_kind_display()} — {self.ton_number}"


# ---------------------------------------------------------------------------
# مرتجع من العملاء: كمية بالطن من غير رقم طن ولا رقم C
# ---------------------------------------------------------------------------

CUSTOMER_RETURN_DISPOSALS = [
    ("dispose", _("تصرف")),
    ("sale", _("بيع")),
    ("load", _("تحميل")),
]


class CustomerReturn(models.Model):
    """كمية راجعة من عميل — بالطن وبس، من غير رقم طن ولا رقم C.

    بتدخل رصيد المخزن ككمية مجرّدة (مش بجزة)، وبتفضل فيه لحد ما يتسجل
    التصرف فيها. عشان كده مالهاش أي علاقة بجدول البجزات: ما ينفعش تتحمّل
    ولا تتسلّم زي طن برقم، وما بتظهرش في قوايم التحميل ولا التسليم.
    """

    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="returns"
    )
    customer_name = models.CharField(_("العميل"), max_length=120)
    returned_on = models.DateField(_("تاريخ المرتجع"))
    tons = models.DecimalField(_("الكمية بالطن"), max_digits=10, decimal_places=2)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="customer_returns"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_returns",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)
    # آخر تعديل وآخر مسح: بيتحفظوا عشان الحركة تفضل في سجل النشاط بعد الحذف.
    edited_at = models.DateTimeField(_("وقت آخر تعديل"), null=True, blank=True)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_returns_edited",
    )
    deleted_at = models.DateTimeField(_("وقت المسح"), null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_returns_deleted",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("مرتجع من العملاء")
        verbose_name_plural = _("مرتجعات العملاء")

    @property
    def disposed_tons(self):
        """اللي اتصرف فيه بالفعل — مجموع التصرفات المسجلة اللي ما اتمسحتش."""
        total = self.disposals.filter(deleted_at__isnull=True).aggregate(total=models.Sum("tons"))["total"]
        return total or Decimal("0")

    @property
    def remaining_tons(self):
        """الباقي في المخزن من الكمية دي."""
        return (self.tons or Decimal("0")) - self.disposed_tons

    @property
    def is_open(self):
        return self.remaining_tons > 0

    def __str__(self):
        return f"{self.customer_name} — {trim_decimal(self.tons)} طن"


class CustomerReturnDisposal(models.Model):
    """التصرف في كمية من مرتجع العملاء: تصرف أو بيع أو تحميل — بالطن."""

    customer_return = models.ForeignKey(
        CustomerReturn, on_delete=models.CASCADE, related_name="disposals"
    )
    kind = models.CharField(_("نوع التصرف"), max_length=8, choices=CUSTOMER_RETURN_DISPOSALS)
    tons = models.DecimalField(_("الكمية بالطن"), max_digits=10, decimal_places=2)
    disposed_on = models.DateField(_("تاريخ التصرف"))
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_return_disposals",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)
    deleted_at = models.DateTimeField(_("وقت المسح"), null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_return_disposals_deleted",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("تصرف في مرتجع عملاء")
        verbose_name_plural = _("تصرفات مرتجع العملاء")

    def __str__(self):
        return f"{self.get_kind_display()} — {trim_decimal(self.tons)} طن"


# ---------------------------------------------------------------------------
# إخطارات المبيعات
# ---------------------------------------------------------------------------

SALES_KINDS = [
    ("export", "اخطار تصدير"),
    ("local", "عميل محلى"),
]

SALES_ITEM_CODE = "400001076"
SALES_ITEM_NAME = "ثنائي فوسفات الكالسيوم"
SALES_SECTOR = "DCP"

SALES_UNITS = [
    ("TO", "طن"),
    ("KG", "كجم"),
    ("BAG", "شيكارة"),
]

SALES_PALLETS = [
    ("pallets", "رص على بالات"),
    ("sacks", "رص على شكاير"),
]

SALES_PALLET_LABELS = dict(SALES_PALLETS)
SALES_UNIT_LABELS = dict(SALES_UNITS)
SALES_KIND_LABELS = dict(SALES_KINDS)


class ChatRoom(models.Model):
    """غرفة شات: العام لكل المستخدمين، وردية A/B/C/D، أو شخصي بين اتنين."""

    KIND_GENERAL = "general"
    KIND_SHIFT = "shift"
    KIND_DM = "dm"
    KIND_CHOICES = [
        (KIND_GENERAL, _("عام")),
        (KIND_SHIFT, _("وردية")),
        (KIND_DM, _("شخصي")),
    ]

    kind = models.CharField(_("النوع"), max_length=10, choices=KIND_CHOICES)
    shift_group = models.CharField(_("الوردية"), max_length=1, blank=True)
    dm_key = models.CharField(_("مفتاح الشخصي"), max_length=20, blank=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["kind", "shift_group"]
        verbose_name = _("غرفة شات")
        verbose_name_plural = _("غرف الشات")

    def __str__(self):
        return self.title

    @property
    def title(self):
        if self.kind == self.KIND_GENERAL:
            return _("الشات العام")
        if self.kind == self.KIND_SHIFT:
            return f"{_('شات وردية')} {self.shift_group}"
        return _("محادثة شخصية")

    @classmethod
    def general(cls):
        room, _created = cls.objects.get_or_create(kind=cls.KIND_GENERAL)
        return room

    @classmethod
    def shift(cls, group):
        room, _created = cls.objects.get_or_create(kind=cls.KIND_SHIFT, shift_group=group)
        return room

    @classmethod
    def dm(cls, user_a, user_b):
        low, high = sorted([user_a.pk, user_b.pk])
        key = f"{low}-{high}"
        room, _created = cls.objects.get_or_create(kind=cls.KIND_DM, dm_key=key)
        return room

    def partner(self, user):
        """الطرف التاني في المحادثة الشخصية."""
        if self.kind != self.KIND_DM or not self.dm_key:
            return None
        low, high = self.dm_key.split("-")
        other_id = int(high) if str(user.pk) == low else int(low)
        from django.contrib.auth import get_user_model

        return get_user_model().objects.filter(pk=other_id).first()

    def sees(self, user):
        """هل المستخدم ده من حقّه يشوف الغرفة؟"""
        if not getattr(user, "is_authenticated", False):
            return False
        if self.kind == self.KIND_GENERAL:
            return True
        if self.kind == self.KIND_SHIFT:
            return bool(user.shift_group) and user.shift_group == self.shift_group
        if self.kind == self.KIND_DM:
            return str(user.pk) in (self.dm_key or "").split("-")
        return False


class ChatMessage(models.Model):
    """رسالة في غرفة شات."""

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_chat_messages",
        verbose_name=_("الكاتب"),
    )
    text = models.TextField(_("الرسالة"))
    created_at = models.DateTimeField(_("الوقت"), default=timezone.now)

    class Meta:
        ordering = ["created_at"]
        verbose_name = _("رسالة")
        verbose_name_plural = _("الرسايل")

    def __str__(self):
        return self.text[:40]

    @property
    def author_label(self):
        if not self.author:
            return _("مستخدم محذوف")
        return self.author.get_full_name() or self.author.username

    @property
    def initial(self):
        return (self.author_label or "?").strip()[:1]


class ChatRead(models.Model):
    """آخر مرة كل مستخدم فتح الغرفة — منها بيتحسب غير المقروء."""

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dcp_chat_reads"
    )
    last_read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = (("room", "user"),)
        verbose_name = _("قراءة شات")
        verbose_name_plural = _("قراءات الشات")


class SalesNotification(models.Model):
    """إخطار مبيعات: تصدير أو عميل محلى.

    الرقم مسلسل لوحده لكل نوع، والصنف والقطاع ثابتين على مستوى الموديل
    عشان ما يتكتبوش كل مرة.
    """

    kind = models.CharField(_("النوع"), max_length=10, choices=SALES_KINDS)
    number = models.PositiveIntegerField(_("اخطار رقم"))
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    sector = models.CharField(_("القطاع"), max_length=30, default=SALES_SECTOR)
    country = models.CharField(_("الدولة"), max_length=60, blank=True)
    pi = models.CharField(_("PI"), max_length=40, blank=True)
    purchase_request = models.CharField(_("طلب شراء"), max_length=60, blank=True)
    customer_name = models.CharField(_("اسم العميل"), max_length=120)
    customer_code = models.CharField(_("كود العميل"), max_length=30, blank=True)
    sales_order = models.CharField(_("امر بيع"), max_length=40, blank=True)
    packing_code = models.CharField(_("كود التعبئة"), max_length=30, blank=True)
    packing_desc = models.CharField(_("وصف كود التعبئة"), max_length=160, blank=True)
    sticker = models.BooleanField(_("الاستيكر"), default=False)
    sticker_url = models.CharField(_("رابط الاستيكر"), max_length=300, blank=True)
    pallets = models.CharField(_("البالتات"), max_length=20, blank=True)
    container_cap = models.CharField(_("سعة الحاوية"), max_length=30, blank=True)
    sacks = models.CharField(_("الشكائر"), max_length=60, blank=True)
    bags = models.CharField(_("الباجزات"), max_length=60, blank=True)
    notes = models.CharField(_("ملاحظات"), max_length=200, blank=True)
    batch_no = models.CharField(_("Batch No"), max_length=40, blank=True)
    pro_date = models.CharField(_("Pro Date"), max_length=20, blank=True)
    exp_date = models.CharField(_("Exp Date"), max_length=20, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_sales_notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-number"]
        verbose_name = _("اخطار مبيعات")
        verbose_name_plural = _("اخطارات المبيعات")
        constraints = [
            models.UniqueConstraint(fields=["kind", "number"], name="dcp_sales_kind_number"),
        ]

    def __str__(self):
        return f"{SALES_KIND_LABELS.get(self.kind, self.kind)} {self.number}"

    @property
    def kind_label(self):
        return SALES_KIND_LABELS.get(self.kind, self.kind)

    @property
    def total_quantity(self):
        """إجمالي الدفعات لو فيه دفعات، وإلا إجمالي الأصناف (إخطار قديم)."""
        total = sum((line.quantity for line in self.instalments.all()), Decimal("0"))
        if total:
            return total
        return sum((line.quantity for line in self.items.all()), Decimal("0"))

    @property
    def pi_label(self):
        """«G115 · G116» — كل الـ PI في الإخطار."""
        return " · ".join(line.pi for line in self.instalments.all() if line.pi)

    @property
    def batch_label(self):
        return " · ".join(line.batch_no for line in self.instalments.all() if line.batch_no)

    @property
    def quantity_label(self):
        """«80 طن» — مجموع كميات السطور بالوحدة اللي على السطر الأول."""
        total = self.total_quantity
        if not total:
            return ""
        first = self.items.first()
        unit = SALES_UNIT_LABELS.get(first.unit, first.unit) if first else ""
        return f"{trim_decimal(total)} {unit}".strip()

    @property
    def pallets_label(self):
        return SALES_PALLET_LABELS.get(self.pallets, "")


def trim_decimal(value):
    """80.00 → «80» و 80.50 → «80.5»."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


class SalesNotificationItem(models.Model):
    """سطر صنف في الإخطار — اسم الصنف ثابت، والكمية والملاحظات بتتكتب."""

    notification = models.ForeignKey(
        SalesNotification, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("الإخطار"),
    )
    code = models.CharField(_("كود الصنف"), max_length=30, blank=True)
    name = models.CharField(_("اسم الصنف"), max_length=120, default=SALES_ITEM_NAME)
    quantity = models.DecimalField(
        _("الكمية"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    unit = models.CharField(_("الوحدة"), max_length=10, default="TO", choices=SALES_UNITS)
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = _("سطر صنف")
        verbose_name_plural = _("سطور الأصناف")

    def __str__(self):
        return f"{self.name} — {trim_decimal(self.quantity)}"


class SalesInstalment(models.Model):
    """دفعة في الإخطار: الإخطار الواحد ممكن يخرج على أكتر من دفعة.

    كل دفعة ليها PI وباتش وكمية وحاوية وتواريخ لوحدها، والباتش بيمشي مع الـ PI.
    """

    notification = models.ForeignKey(
        SalesNotification, on_delete=models.CASCADE, related_name="instalments",
        verbose_name=_("الإخطار"),
    )
    pi = models.CharField(_("PI"), max_length=40, blank=True)
    batch_no = models.CharField(_("الباتش"), max_length=40, blank=True)
    quantity = models.DecimalField(
        _("الكمية (طن)"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    bags = models.CharField(_("الباجزات"), max_length=60, blank=True)
    sacks = models.CharField(_("الشكاير"), max_length=60, blank=True)
    pallets = models.CharField(_("البالتات"), max_length=20, blank=True)
    container_cap = models.CharField(_("سعة الحاوية"), max_length=30, blank=True)
    pro_date = models.CharField(_("Pro Date"), max_length=20, blank=True)
    exp_date = models.CharField(_("Exp Date"), max_length=20, blank=True)
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = _("دفعة")
        verbose_name_plural = _("الدفعات")

    def __str__(self):
        return f"{self.pi or '—'} · {self.batch_no or '—'}"

    @property
    def quantity_label(self):
        return trim_decimal(self.quantity)

    @property
    def pallets_label(self):
        return SALES_PALLET_LABELS.get(self.pallets, "")


class SalesNotice(models.Model):
    """إشعار تغيير في إخطارات المبيعات — بيوصل لكل المستخدمين.

    كل سطر بيوصف تغيير واحد حصل، وبيفضل غير مقروء لكل مستخدم لحد ما
    يقفل البوب أب بتاعه.
    """

    NOTICE_KINDS = [("add", "اضافة"), ("edit", "تعديل")]

    kind = models.CharField(_("نوع التغيير"), max_length=10, choices=NOTICE_KINDS)
    title = models.CharField(_("العنوان"), max_length=160)
    customer = models.CharField(_("العميل"), max_length=120, blank=True)
    item_summary = models.CharField(_("الصنف والكمية"), max_length=160, blank=True)
    change_summary = models.CharField(_("اللي اتغير"), max_length=400, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_sales_notices",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("إشعار مبيعات")
        verbose_name_plural = _("إشعارات المبيعات")

    def __str__(self):
        return f"{self.get_kind_display()} — {self.title}"

    @property
    def actor_label(self):
        if not self.actor:
            return ""
        return self.actor.get_full_name() or self.actor.username


class SalesNoticeSeen(models.Model):
    """قفل الإشعار لمستخدم واحد. الإشعار بيفضل ظاهر لباقي المستخدمين."""

    notice = models.ForeignKey(
        SalesNotice, on_delete=models.CASCADE, related_name="seen_by",
        verbose_name=_("الإشعار"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dcp_sales_seen",
        verbose_name=_("المستخدم"),
    )
    seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = _("إشعار مقروء")
        verbose_name_plural = _("إشعارات مقروءة")
        constraints = [
            models.UniqueConstraint(fields=["notice", "user"], name="dcp_sales_notice_one_per_user"),
        ]


class ExportBagsLoading(models.Model):
    """قائمة تحميل بجزات التصدير: الإخطار والدفعة فوق، والحاويات تحت.

    أرقام البجزات مش بتتكتب هنا — بتتقرأ من التجهيز على نفس الـ PI،
    وأوزان الحاويات بس هي اللي بتتكتب. أخصائي الجودة هو اللي بيسجّل،
    وكيميائي الوردية بيتختار من ناس الوردية.
    """

    section = models.CharField(
        _("القسم"), max_length=14, choices=LOADING_SECTIONS, default="bags_export",
        help_text=_("بجزات تصدير ولا شكاير تصدير — القايمتين منفصلتين."),
    )
    notification = models.ForeignKey(
        "SalesNotification", on_delete=models.PROTECT, related_name="export_bags_loadings",
        verbose_name=_("الإخطار"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", on_delete=models.PROTECT, related_name="export_bags_loadings",
        verbose_name=_("الدفعة"),
    )
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="export_bags_loadings", verbose_name=_("الوردية"),
    )
    qc_specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_export_bags_loadings", verbose_name=_("أخصائي الجودة"),
    )
    qc_specialist_name = models.CharField(_("اسم أخصائي الجودة"), max_length=120, blank=True)
    qc_chemist = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_export_bags_chemist_loadings", verbose_name=_("كيميائي الوردية"),
    )
    qc_chemist_name = models.CharField(_("اسم كيميائي الوردية"), max_length=120, blank=True)
    qc_chemist_role = models.CharField(_("دور كيميائي الوردية"), max_length=20, blank=True)
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("تحميل بجزات تصدير")
        verbose_name_plural = _("تحميل بجزات التصدير")

    def __str__(self):
        return f"بجزات تصدير — إخطار {self.notification.number} · PI {self.instalment.pi}"

    @property
    def containers_total(self):
        """عدد أرقام الحاويات: السطر ممكن يشيل حاويتين بأوزان واحدة."""
        return sum(1 for row in self.containers.all() if row.container_no) + sum(
            1 for row in self.containers.all() if row.container_no_2
        )


class ExportBagsContainer(models.Model):
    """حاوية في قائمة بجزات التصدير: رقمها ووزنها القائم والصافي."""

    loading = models.ForeignKey(
        ExportBagsLoading, on_delete=models.CASCADE, related_name="containers",
        verbose_name=_("قائمة التحميل"),
    )
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    container_no_2 = models.CharField(_("رقم الحاوية التاني"), max_length=40, blank=True)
    gross_wt = models.DecimalField(
        _("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    net_wt = models.DecimalField(
        _("Net WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("حاوية تحميل")
        verbose_name_plural = _("حاويات التحميل")

    def __str__(self):
        return self.container_no or "—"


class ChurchBagProduction(models.Model):
    """إنتاج بجزات الكنسه: بالكمية مش بأرقام الطن والـ C.

    منفصل تمامًا عن بجزات المصنع — مالوش علاقة بـ Bag ولا بدورة الأرقام،
    وبيتسجل بالكمية على وردية وتاريخ.
    """

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_bag_productions", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    quantity = models.PositiveIntegerField(_("الكمية"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_bag_productions",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("إنتاج بجزات الكنسه")
        verbose_name_plural = _("إنتاج بجزات الكنسه")

    def __str__(self):
        return f"{self.quantity} — {self.date:%d/%m/%Y}"

    @property
    def shift_label(self):
        """«C-3» من رقم الوردية ومجموعتها."""
        return f"{self.shift_group or '—'}-{self.shift_no}"


# مصادر صرف البجزات لمصنع حمض الفسفوريك: المستخدم بيختار المصدر لكل تسجيل.
CHURCH_ACID_SOURCES = [
    ("store_waste", _("هادر المخزن")),
    ("broom", _("رصيد الكنسة")),
    ("industrial", _("رصيد الصناعى")),
]
# مصدر قديم اتشال من القايمة: صفوفه القديمة بتفضل في الجدول وبتتعرض باسمها.
CHURCH_ACID_LEGACY_SOURCES = {
    "floor": _("بجزات أرضية الإنتاج"),
}


class ChurchIndustrialConversion(models.Model):
    """تدوير بجزات الكنسه لصناعى: الكنسه الداخلة والصناعى الناتج.

    زي إنتاج بجزات الكنسه: بالكمية على وردية وتاريخ، منفصل تمامًا عن بجزات
    المصنع ودورة الأرقام. الحقلين مع بعض عشان لو النسبة مش 1:1 تتحفظ زي ما هي.
    """

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_conversions", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    broom_quantity = models.PositiveIntegerField(_("بجزات الكنسه الداخلة"))
    industrial_quantity = models.PositiveIntegerField(_("بجزات الصناعى الناتجة"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_conversions",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("تدوير بجزات الكنسه فى صناعى")
        verbose_name_plural = _("تدوير بجزات الكنسه فى صناعى")

    def __str__(self):
        return f"{self.broom_quantity} → {self.industrial_quantity} — {self.date:%d/%m/%Y}"

    @property
    def shift_label(self):
        return f"{self.shift_group or '—'}-{self.shift_no}"


class ChurchIndustrialIssue(models.Model):
    """تسليم البجزات الصناعى للمخزن: كمية بجزات صناعى بتتسلّم للمخزن على وردية."""

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_issues", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    quantity = models.PositiveIntegerField(_("الكمية"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_issues",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("تسليم البجزات الصناعى للمخزن")
        verbose_name_plural = _("تسليم البجزات الصناعى للمخزن")

    def __str__(self):
        return f"{self.quantity} — {self.date:%d/%m/%Y}"

    @property
    def shift_label(self):
        return f"{self.shift_group or '—'}-{self.shift_no}"


class ChurchAcidIssue(models.Model):
    """صرف البجزات لمصنع حمض الفسفوريك: كمية مع المصدر اللي بتتخصم منه.

    المصدر بيتحدد في كل تسجيل: هادر المخزن، رصيد الكنسة، رصيد الصناعى، أو
    بجزات أرضية الإنتاج — عشان ما نحددش بالنيابة عن المستخدم أي رصيد بيتخصم.
    """

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_acid_issues", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    source = models.CharField(
        _("المصدر"), max_length=14, choices=CHURCH_ACID_SOURCES, default="industrial",
    )
    quantity = models.PositiveIntegerField(_("الكمية"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_acid_issues",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("صرف البجزات لمصنع حمض الفسفوريك")
        verbose_name_plural = _("صرف البجزات لمصنع حمض الفسفوريك")

    def __str__(self):
        return f"{self.quantity} — {self.source_label} — {self.date:%d/%m/%Y}"

    @property
    def source_label(self):
        """اسم المصدر — وبيشتغل للصفوف القديمة اللي مصدرها اتشال من القايمة."""
        labels = dict(CHURCH_ACID_SOURCES)
        labels.update(CHURCH_ACID_LEGACY_SOURCES)
        return labels.get(self.source, self.source)

    @property
    def shift_label(self):
        return f"{self.shift_group or '—'}-{self.shift_no}"


LOCAL_LOADING_KINDS = [
    ("فرش", _("فرش")),
    ("بالتات", _("بالتات")),
]


class LocalLoading(models.Model):
    """قائمة تحميل محلي: العميل ونوع التحميل والأوزان — من غير إخطار ولا حاويات.

    شكاير محلي بتاخد من الكميات المتجهّزة في المخزن، وده رأس القائمة اللي
    بيتسجل عليها العميل ونوع التحميل (فرش أو بالتات).
    """

    section = models.CharField(
        _("القسم"), max_length=14, choices=LOADING_SECTIONS, default="sacks_local",
    )
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("الوردية"),
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("اسم العميل"),
    )
    customer_name = models.CharField(_("اسم العميل"), max_length=120, blank=True)
    car_number = models.CharField(_("عربية"), max_length=40, blank=True)
    notification = models.ForeignKey(
        "SalesNotification", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("إخطار التصدير"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("PI"),
    )
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    qc_specialist_name = models.CharField(_("أخصائي الجودة"), max_length=120, blank=True)
    qc_chemist = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_local_loadings", verbose_name=_("كيميائي الوردية"),
    )
    qc_chemist_name = models.CharField(_("اسم كيميائي الوردية"), max_length=120, blank=True)
    qc_chemist_role = models.CharField(_("دور كيميائي الوردية"), max_length=20, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_local_loadings_created",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("تحميل محلي")
        verbose_name_plural = _("تحميل محلي")

    def __str__(self):
        return f"{self.customer_name or '—'} — {self.date:%d/%m/%Y}"

    @property
    def gross_total(self):
        return sum((row.gross_wt for row in self.rows.all()), Decimal("0"))

    @property
    def net_total(self):
        return sum((row.net_wt for row in self.rows.all()), Decimal("0"))


class LocalLoadingRow(models.Model):
    """سطر في قائمة التحميل المحلي: نوع التحميل (فرش/بالتات) والوزن القائم والصافي."""

    loading = models.ForeignKey(
        LocalLoading, on_delete=models.CASCADE, related_name="rows", verbose_name=_("القائمة"),
    )
    loading_type = models.CharField(
        _("نوع التحميل"), max_length=10, choices=LOCAL_LOADING_KINDS, blank=True, default="",
    )
    gross_wt = models.DecimalField(_("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0"))
    net_wt = models.DecimalField(_("Net WT"), max_digits=12, decimal_places=2, default=Decimal("0"))
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("سطر تحميل محلي")
        verbose_name_plural = _("سطور التحميل المحلي")

    def __str__(self):
        return f"{self.loading_type} — {self.net_wt}"
