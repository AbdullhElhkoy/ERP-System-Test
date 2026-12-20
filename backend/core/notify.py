"""إنشاء الإشعارات من أي مكان في النظام."""

from django.contrib.contenttypes.models import ContentType

from .models import Notification


def notify(kind, title, body="", url="", user=None, level=Notification.LEVEL_INFO, obj=None):
    content_type = ContentType.objects.get_for_model(obj) if obj is not None else None
    return Notification.objects.create(
        kind=kind,
        level=level,
        title=title,
        body=body,
        url=url,
        user=user,
        content_type=content_type,
        object_id=getattr(obj, "pk", None) if obj is not None else None,
    )


def notify_stage(obj, title, body="", url=""):
    return notify(Notification.KIND_STAGE, title, body=body, url=url, obj=obj)


def notify_out_of_limit(obj, title, body="", url=""):
    return notify(
        Notification.KIND_OUT_OF_LIMIT, title, body=body, url=url, obj=obj,
        level=Notification.LEVEL_WARNING,
    )
