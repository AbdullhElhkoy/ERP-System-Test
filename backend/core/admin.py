from django.contrib import admin

from .models import Notification, StageDepartment, StagePhoto
from .stages import STAGES


@admin.register(StagePhoto)
class StagePhotoAdmin(admin.ModelAdmin):
    list_display = ("stage", "caption", "content_type", "object_id", "uploaded_by", "uploaded_at")
    list_filter = ("stage", "content_type")
    search_fields = ("caption",)
    readonly_fields = ("uploaded_at",)


@admin.register(StageDepartment)
class StageDepartmentAdmin(admin.ModelAdmin):
    """إسناد كل مرحلة لإدارتها: منه تُحسب مستلمو الإشعارات."""

    list_display = ("stage_key", "department", "plant", "notes")
    list_filter = ("plant", "department")
    list_editable = ("department", "notes")
    ordering = ("stage_key",)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        field = form.base_fields.get("stage_key")
        if field is not None:
            field.widget = field.widget.__class__(
                choices=[(key, f"{spec['ar']} ({key})") for key, spec in STAGES.items()]
            )
        return form


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "title", "stage_key", "department", "plant", "unassigned")
    list_filter = ("kind", "level", "unassigned", "plant", "department")
    search_fields = ("title", "body", "stage_key")
    readonly_fields = ("created_at",)
