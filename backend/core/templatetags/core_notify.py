from django import template

from core.models import Notification

register = template.Library()


@register.simple_tag(name="unread_notifications")
def unread_notifications(user):
    try:
        return Notification.unread_for(user).count()
    except Exception:
        return 0
