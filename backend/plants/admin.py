from django.contrib import admin
from django.shortcuts import redirect

from .models import Company, Plant, Department, Role, OrgPosition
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



@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    """المصانع في الأدمن: الشركة عمود ظاهر، والجديد بيقع تحت الشركة الشغالة."""

    list_display = ("plant_name", "company", "product_type")
    list_filter = ("company",)
    search_fields = ("plant_name",)

    def get_queryset(self, request):
        """غير السوبر يوزر بيشوف مصانع نطاقه هو بس — زي باقي شاشات الأدمن المقفولة على المصنع."""
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        from custom_permissions.models import get_viewable_plant_ids

        return qs.filter(plant_id__in=get_viewable_plant_ids(request.user).values("plant_id"))

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        company = getattr(request, "company", None)
        field = form.base_fields.get("company")
        if company and field is not None:
            field.initial = company
            field.queryset = Company.objects.filter(pk=company.pk)
        return form

    def save_model(self, request, obj, form, change):
        if not obj.company_id:
            obj.company = getattr(request, "company", None) or Company.objects.order_by("pk").first()
        super().save_model(request, obj, form, change)

admin.site.register(Department)
admin.site.register(Role)
admin.site.register(OrgPosition)