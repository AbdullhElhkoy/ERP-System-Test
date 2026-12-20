from django.utils.translation import gettext_lazy as _

from .production import ProductionBatch


class ProductionSection(ProductionBatch):
    """مدخل قسم الإنتاج في القائمة الجانبية — يفتح لوحة الإنتاج لا قائمة الدفعات."""

    class Meta:
        proxy = True
        verbose_name = _("Production")
        verbose_name_plural = _("Production")
