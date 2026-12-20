"""عزل الشركات: الشركة الحالية في سياق الطلب، ومدير استعلامات يقفل بالشركة."""

import threading

from django.db import models

_state = threading.local()


def set_current_company(company_id):
    _state.company_id = company_id


def get_current_company_id():
    return getattr(_state, "company_id", None)


class CompanyScopedQuerySet(models.QuerySet):
    def for_company(self, company_id):
        if company_id is None:
            return self.none()
        return self.filter(company_id=company_id)


class CompanyScopedManager(models.Manager):
    """بيفلتر تلقائيًا على الشركة الحالية؛ لو مفيش شركة في السياق يرجّع صفر صفوف."""

    def get_queryset(self):
        qs = CompanyScopedQuerySet(self.model, using=self._db)
        company_id = get_current_company_id()
        if company_id is None:
            return qs.none()
        return qs.filter(company_id=company_id)

    def all_companies(self):
        return CompanyScopedQuerySet(self.model, using=self._db)
