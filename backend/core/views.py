"""شاشة صور المرحلة: معرض صور أي سجل (لوط / باتش / طلبية / عينة / شحنة) ورفع صورة جديدة."""

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.utils.translation import get_language

from .models import StagePhoto

KINDS = {
    "lot": ("factory", "productionbatch", "اللوط"),
    "batch": ("factory", "qualitybatch", "الباتش"),
    "order": ("orders", "salesorder", "الطلبية"),
    "sample": ("lab", "sample", "العينة"),
    "delivery": ("raw_materials", "rawmaterialdelivery", "الشحنة"),
}


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _resolve(kind, object_id):
    from django.apps import apps

    spec = KINDS.get(kind)
    if not spec or not object_id:
        return None
    try:
        model = apps.get_model(spec[0], spec[1])
    except LookupError:
        return None
    return model.objects.filter(pk=object_id).first()


@staff_member_required
def photo_gallery(request):
    kind = request.GET.get("kind") or "batch"
    object_id = request.GET.get("id")

    if request.method == "POST":
        obj = _resolve(request.POST.get("kind"), request.POST.get("id"))
        if obj is None:
            return HttpResponseBadRequest(_t("السجل غير موجود", "Record not found"))
        image = request.FILES.get("image")
        if not image:
            return HttpResponseBadRequest(_t("اختر صورة", "Choose an image"))
        StagePhoto.objects.create(
            stage=request.POST.get("stage") or StagePhoto.STAGE_OTHER,
            image=image,
            caption=(request.POST.get("caption") or "").strip()[:200],
            content_object=obj,
            uploaded_by=request.user if request.user.is_authenticated else None,
        )
        # رجوع لنفس الصفحة بعد الرفع
        from django.shortcuts import redirect
        return redirect(f"{request.path}?kind={request.POST.get('kind')}&id={request.POST.get('id')}")

    obj = _resolve(kind, object_id)
    photos = StagePhoto.for_object(obj).select_related("uploaded_by") if obj else StagePhoto.objects.none()

    context = {
        **admin.site.each_context(request),
        "title": _t("صور المرحلة", "Stage photos"),
        "kind": kind,
        "object_id": object_id,
        "obj": obj,
        "kind_label": KINDS.get(kind, ("", "", kind))[2],
        "photos": photos,
        "stages": StagePhoto.STAGE_CHOICES,
        "kinds": [(key, spec[2]) for key, spec in KINDS.items()],
    }
    return render(request, "core/photos.html", context)
