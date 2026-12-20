"""إنشاء الإشعارات من أي مكان في النظام.

الإشعار الموجّه لمرحلة بيتحسب مستلموه من الصلاحيات والإسنااد الإداري والمصانع
(core.recipients)، وبياخد رابطًا مباشرًا لشاشة المرحلة على السجل نفسه.
"""

from django.contrib.contenttypes.models import ContentType

from . import recipients as recipient_rules
from .models import Notification, NotificationRecipient
from .stages import next_stage_for, stage_label, stage_link


def notify(
    kind, title, body="", url="", user=None, level=Notification.LEVEL_INFO, obj=None,
    stage_key="", plant=None, department=None, recipients=None, unassigned=False,
):
    content_type = ContentType.objects.get_for_model(obj) if obj is not None else None
    notification = Notification.objects.create(
        kind=kind,
        level=level,
        title=title,
        body=body,
        url=url,
        user=user,
        stage_key=stage_key or "",
        plant=plant,
        department=department,
        unassigned=unassigned,
        content_type=content_type,
        object_id=getattr(obj, "pk", None) if obj is not None else None,
    )
    for person in recipients or ():
        NotificationRecipient.objects.get_or_create(notification=notification, user=person)
    return notification


def notify_stage(obj, title, body="", url=""):
    return notify(Notification.KIND_STAGE, title, body=body, url=url, obj=obj)


def notify_out_of_limit(obj, title, body="", url="", stage_key="", plant=None,
                        department=None, recipients=None):
    return notify(
        Notification.KIND_OUT_OF_LIMIT, title, body=body, url=url, obj=obj,
        level=Notification.LEVEL_WARNING, stage_key=stage_key, plant=plant,
        department=department, recipients=recipients,
    )


def notify_stage_work(stage_key, title, body="", obj=None, plant=None, level=Notification.LEVEL_INFO,
                      kind=Notification.KIND_STAGE, extra=None, exclude=None, also_stage=None,
                      url=""):
    """إشعار لمرحلة: المستلمون من الصلاحية والإدارة والمصانع، والرابط لسجلها.

    also_stage: مرحلة تانية بتستلم نفس الإشعار (زي الإدارة اللي يملك السجل).
    """
    people, department, assigned = recipient_rules.resolve(stage_key, plant)
    if also_stage:
        other, _, _ = recipient_rules.resolve(also_stage, plant)
        people = list(people) + [p for p in other if p not in list(people)]
    if extra:
        people = list(people) + [p for p in extra if p not in people]
    if exclude is not None:
        people = [p for p in people if p.pk != getattr(exclude, "pk", None)]
    assigned = bool(people)
    return notify(
        kind,
        title,
        body=body,
        url=url or stage_link(stage_key, obj, plant=plant),
        obj=obj,
        level=level,
        stage_key=stage_key,
        plant=plant,
        department=department,
        recipients=people,
        unassigned=not assigned,
    )


def notify_next(record, title="", body="", level=Notification.LEVEL_INFO, plant=None,
                kind=Notification.KIND_STAGE, exclude=None):
    """المرحلة اللي دورها الآن على السجل: إشعار لمستلميها برابط مباشر لسجلهم.

    لو السجل خلص أو اتقفل، مفيش إشعار. ولو المرحلة مش مسندة، الإشعار بيتسجل
    «غير مسند» وبيظهر لصاحب صلاحية رؤية كل الإشعارات، بدل ما يختفي.
    """
    key = next_stage_for(record)
    if not key:
        return None
    if plant is None:
        plant = getattr(record, "plant", None)
    label = stage_label(key)
    title = title or f"{label} — {record}"
    return notify_stage_work(
        key, title, body=body, obj=record, plant=plant, level=level, kind=kind, exclude=exclude,
    )


def notify_unassigned_stage(stage_key, title, body="", obj=None, plant=None,
                            level=Notification.LEVEL_WARNING):
    """مرحلة مالهاش مسؤول: الإشعار بيتسجل باسمها وبيبان لصاحب صلاحية رؤية الكل."""
    return notify(
        Notification.KIND_OUT_OF_LIMIT,
        title,
        body=body,
        url=url or stage_link(stage_key, obj, plant=plant),
        obj=obj,
        level=level,
        stage_key=stage_key,
        plant=plant,
        unassigned=True,
    )
