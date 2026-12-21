"""فلاتر الشركة للاستعلامات المباشرة بالـ pk.

المصانع نفسها مقفولة على الشركة الحالية بمدير الاستعلامات، فأي شاشة بتوصل للمصنع
بتوصل لشركتها. اللي بيفلت هو السجل اللي بيتقرأ بـ pk لوحده (لوط، باتش، شحنة) من
غير ما يعدّي على المصنع — الفلاتر دي بتقفل الفتحة دي:

    get_object_or_404(Shipment, pk=shipment_id, **company_lookup(request))

لو مفيش شركة في الطلب (أوامر إدارة، ترحيلات) الفلتر بيرجع فاضي، يعني زي الأول.
"""


def company_lookup(request, path="plant"):
    """فلتر {"plant__company": الشركة الحالية} أو {} لما مفيش شركة."""
    company = getattr(request, "company", None)
    if company is None:
        return {}
    return {f"{path}__company": company}
