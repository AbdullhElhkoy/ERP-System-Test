from django.utils.translation import gettext_lazy as _

from .org_models import Company


class OrgStructure(Company):
    """مدخل «الهيكل التنظيمي» في القائمة الجانبية — يفتح الشجرة لا قائمة الشركات."""

    class Meta:
        proxy = True
        verbose_name = _("Organisation structure")
        verbose_name_plural = _("Organisation structure")
