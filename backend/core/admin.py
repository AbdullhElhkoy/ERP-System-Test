from django.contrib import admin

from .models import StagePhoto


@admin.register(StagePhoto)
class StagePhotoAdmin(admin.ModelAdmin):
    list_display = ("stage", "caption", "content_type", "object_id", "uploaded_by", "uploaded_at")
    list_filter = ("stage", "content_type")
    search_fields = ("caption",)
    readonly_fields = ("uploaded_at",)
