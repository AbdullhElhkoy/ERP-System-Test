"""عزل الشركات: الشركة الحالية في سياق الطلب، ومدير استعلامات بيقفل عليها.

الشركة هي جذر النظام: كل مصنع تابع لشركة، وكل اللي بيحصل جوه المصنع (مخازن،
إدارات، لوطات، باتشات، شحنات، تقارير) تابع للشركة من خلال المصنع.

الفكرة هنا: من غير ما نلمس 60 مكان بيعمل Plant.objects، بنحط الشركة الحالية في
thread-local وقت الطلب، والمدير بيرجّع صفوفها بس. بره الطلبات (أوامر الإدارة،
الترحيلات، التصفير) مفيش شركة في السياق، فالمدير بيرجّع كل الشركات زي الأول.
"""

import threading
from contextlib import contextmanager

from django.db import models

_state = threading.local()


def set_current_company(company_id):
    _state.company_id = company_id


def get_current_company_id():
    return getattr(_state, "company_id", None)


def clear_current_company():
    _state.company_id = None


class CompanyScopedQuerySet(models.QuerySet):
    def for_company(self, company_id):
        """صفوف شركة معيّنة؛ None معناها من غير فلتر (كل الشركات)."""
        if company_id is None:
            return self
        return self.filter(company_id=company_id)


class CompanyScopedManager(models.Manager.from_queryset(CompanyScopedQuerySet)):
    """مدير بيقفل على الشركة الحالية، وبيرجّع الكل لما مفيش شركة في السياق."""

    def get_queryset(self):
        qs = super().get_queryset()
        company_id = get_current_company_id()
        if company_id is None:
            return qs
        return qs.filter(company_id=company_id)

    def all_companies(self):
        """كل الصفوف في كل الشركات — للتبديل بين الشركات والتصفير والشاشات الإدارية."""
        return models.QuerySet(self.model, using=self._db)


class CompanyScopedOrderManager(models.Manager.from_queryset(CompanyScopedQuerySet)):
    """زي اللي فوق، بس للجداول اللي عمود الشركة فيها nullable (طلبيات قديمة)."""

    def get_queryset(self):
        qs = super().get_queryset()
        company_id = get_current_company_id()
        if company_id is None:
            return qs
        return qs.filter(models.Q(company_id=company_id) | models.Q(company_id__isnull=True))

    def all_companies(self):
        return models.QuerySet(self.model, using=self._db)


@contextmanager
def all_companies_scope():
    """جوه البلوك ده المدراء المقفولين بيرجّعوا كل الشركات (تصفير، تقارير إدارية)."""
    previous = get_current_company_id()
    set_current_company(None)
    try:
        yield
    finally:
        set_current_company(previous)
