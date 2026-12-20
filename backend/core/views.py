"""شاشة صور المرحلة: معرض صور أي سجل (لوط / باتش / طلبية / عينة / شحنة) ورفع صورة جديدة."""

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.utils.translation import get_language

from .models import Notification, NotificationRecipient, StagePhoto

KINDS = {
    "lot": ("factory", "productionbatch", "اللوط"),
    "batch": ("factory", "qualitybatch", "الباتش"),
    "order": ("orders", "salesorder", "الطلبية"),
    "sample": ("lab", "sample", "العينة"),
    "delivery": ("raw_materials", "rawmaterialdelivery", "الشحنة"),
}


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _notify_record_owner(obj, kind, title, body="", author=None, fallback_url=""):
    """إشعار أصحاب الخطوة الجاية على السجل — مش اللي كتب الرسالة ولا رفع الصورة."""
    from .notify import notify, notify_next

    note = notify_next(obj, title=title, body=body, kind=kind, exclude=author)
    if note is not None:
        return note
    return notify(kind, title, body=body, url=fallback_url, obj=obj)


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
        photo = StagePhoto.objects.create(
            stage=request.POST.get("stage") or StagePhoto.STAGE_OTHER,
            image=image,
            caption=(request.POST.get("caption") or "").strip()[:200],
            content_object=obj,
            uploaded_by=request.user if request.user.is_authenticated else None,
        )
        _notify_record_owner(
            obj,
            Notification.KIND_MESSAGE,
            _t("صورة جديدة على ", "New photo on ") + str(obj),
            body=(photo.caption or photo.get_stage_display() or "")[:200],
            author=request.user,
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


@staff_member_required
def notifications_page(request):

    if request.method == "POST":
        Notification.mark_all_read(request.user)
        from django.shortcuts import redirect
        return redirect(request.path)

    qs = list(
        Notification.for_user(request.user)
        .select_related("department", "plant")[:200]
    )
    read_ids = set(
        NotificationRecipient.objects.filter(
            user=request.user, read_at__isnull=False, notification__in=qs,
        ).values_list("notification_id", flat=True)
    )
    for note in qs:
        note.mine_read_at = note.created_at if note.pk in read_ids else None
    context = {
        **admin.site.each_context(request),
        "title": _t("الإشعارات", "Notifications"),
        "notifications": qs,
        "unread_count": Notification.unread_for(request.user).count(),
        "sees_everything": Notification.sees_everything(request.user),
    }
    return render(request, "core/notifications.html", context)


@staff_member_required
def work_messages(request):
    kind = request.GET.get("kind") or "batch"
    object_id = request.GET.get("id")
    obj = _resolve(kind, object_id)

    if request.method == "POST":
        from .models import WorkMessage
        from .notify import notify
        from .models import Notification

        obj = _resolve(request.POST.get("kind"), request.POST.get("id"))
        body = (request.POST.get("body") or "").strip()
        if obj is None or not body:
            return HttpResponseBadRequest(_t("اكتب الرسالة واختر السجل", "Write a message and pick a record"))
        message = WorkMessage.objects.create(
            body=body, content_object=obj, author=request.user if request.user.is_authenticated else None,
        )
        _notify_record_owner(
            obj,
            Notification.KIND_MESSAGE,
            _t("رسالة جديدة على ", "New message on ") + str(obj),
            body=body[:200],
            author=request.user,
            fallback_url=f"/messages/?kind={request.POST.get('kind')}&id={request.POST.get('id')}",
        )
        from django.shortcuts import redirect
        return redirect(f"{request.path}?kind={request.POST.get('kind')}&id={request.POST.get('id')}")

    from .models import WorkMessage

    messages = WorkMessage.for_object(obj) if obj else WorkMessage.objects.none()
    context = {
        **admin.site.each_context(request),
        "title": _t("رسائل السجل", "Record messages"),
        "kind": kind,
        "object_id": object_id,
        "obj": obj,
        "messages": messages,
        "kinds": [(key, spec[2]) for key, spec in KINDS.items()],
    }
    return render(request, "core/messages.html", context)


@staff_member_required
def all_screens(request):
    """كل الشاشات في صفحة واحدة: مربعات صغيرة والاسم جواها."""
    from django.contrib import admin as _admin

    context = _admin.site.each_context(request)
    context["title"] = "كل الشاشات" if get_language() == "ar" else "All screens"
    return render(request, "core/screens.html", context)


@staff_member_required
def section_screens(request, key):
    """شاشات قسم واحد من الأقسام."""
    from django.contrib import admin as _admin
    from django.http import Http404
    from django.template import engines

    from factory.templatetags.cfx_i18n import home_section_tiles

    section = home_section_tiles(key)
    if section is None:
        raise Http404("section")
    context = _admin.site.each_context(request)
    context["title"] = section["name"]
    context["section"] = section
    return render(request, "core/section.html", context)
