from django.contrib import admin
from django.shortcuts import redirect

from .models import Plant, Department, Role, OrgPosition
from .org_proxy import OrgStructure


@admin.register(OrgStructure)
class OrgStructureAdmin(admin.ModelAdmin):
    def changelist_view(self, request, extra_context=None):
        return redirect("org_tree")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

admin.site.register(Plant)
admin.site.register(Department)
admin.site.register(Role)
admin.site.register(OrgPosition)