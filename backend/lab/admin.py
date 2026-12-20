from decimal import Decimal

from django.contrib import admin
from django.db.models import Prefetch
from django.shortcuts import render
from django.urls import path
from django.utils import timezone

from .models import Sample, SampleGroup, SampleRequiredTest, SampleTestResult
from factory.models import ConformityRule, TankSample


@admin.register(SampleGroup)
class SampleGroupAdmin(admin.ModelAdmin):
    list_display = ("group_code", "plant", "location_label", "packing_type_name", "is_open", "created_at")
    list_filter = ("plant", "is_open")
    search_fields = ("group_code", "location_label")


@admin.register(Sample)
class SampleAdmin(admin.ModelAdmin):
    list_display = ("sample_code", "source_type", "plant", "status", "collected_at", "created_at")
    list_filter = ("source_type", "plant", "status")
    search_fields = ("sample_code",)
    readonly_fields = ("created_at",)

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path("data/", self.admin_site.admin_view(self.sample_data), name="lab_sample_data"),
        ]
        return custom + urls

    def sample_data(self, request):
        """البيانات: كل العينات في مكان واحد — عينات التناكات وعينات استلام المواد الخام."""
        from warehousing.raw_materials.models import RawMaterialSample

        source = request.GET.get("src", "all")

        rows = []

        if source in ("all", "tank"):
            tank_samples = (
                TankSample.objects.select_related("tank", "tank__plant", "shift")
                .prefetch_related("results__test")
                .order_by("-sampled_at")[:300]
            )
            rules = {}
            for rule in ConformityRule.objects.filter(test__isnull=False):
                rules.setdefault((rule.plant_id, rule.test_id), (rule.min_value, rule.max_value))
            for sample in tank_samples:
                results = list(sample.results.all())
                parts = []
                judged = False
                out_of_spec = False
                for result in results:
                    parts.append(f"{result.test.name}: {result.result}")
                    low_high = rules.get((sample.tank.plant_id, result.test_id))
                    if not low_high or result.result is None:
                        continue
                    low, high = low_high
                    if low is None and high is None:
                        continue
                    judged = True
                    if (low is not None and result.result < low) or (high is not None and result.result > high):
                        out_of_spec = True
                rows.append({
                    "when": sample.sampled_at,
                    "source": "tank",
                    "source_label": "تنك",
                    "origin": f"{sample.tank.plant.plant_name} — {sample.tank.code}",
                    "number": sample.sample_number,
                    "results_text": ", ".join(parts),
                    "test_count": len(results),
                    "shift": sample.shift,
                    "conformity": ("out" if out_of_spec else "in") if judged else "unknown",
                    "url": f"/admin/factory/factoryplant/tank/{sample.tank_id}/",
                    "taken_by": sample.sampled_by,
                })

        if source in ("all", "delivery"):
            receipt_samples = (
                RawMaterialSample.objects.select_related("delivery", "delivery__material", "delivery__supplier")
                .prefetch_related("analyses__test")
                .order_by("-sampled_at")[:300]
            )
            for sample in receipt_samples:
                analyses = list(sample.analyses.all())
                parts = [f"{a.test.test_name}: {a.result}" for a in analyses]
                if analyses:
                    conformed = all(a.is_conforming for a in analyses if a.is_conforming is not None)
                    judged = any(a.is_conforming is not None for a in analyses)
                    conformity = ("in" if conformed else "out") if judged else "unknown"
                else:
                    conformity = "unknown"
                vehicle = sample.delivery.vehicle_number if sample.delivery_id else ""
                material = sample.delivery.material.material_name if sample.delivery_id else sample.material.material_name
                rows.append({
                    "when": sample.sampled_at,
                    "source": "delivery",
                    "source_label": "استلام",
                    "origin": f"{material} — شحنة {vehicle}" if vehicle else material,
                    "number": sample.sample_number,
                    "results_text": ", ".join(parts),
                    "test_count": len(analyses),
                    "shift": None,
                    "conformity": conformity,
                    "url": f"/admin/warehousing/rawmaterialsample/{sample.pk}/change/",
                    "taken_by": sample.sampled_by,
                })

        rows.sort(key=lambda r: r["when"], reverse=True)
        today = timezone.localdate()
        kpi_today = sum(1 for r in rows if r["when"] and timezone.localtime(r["when"]).date() == today)
        kpi_out = sum(1 for r in rows if r["conformity"] == "out")
        kpi_tanks = sum(1 for r in rows if r["source"] == "tank")

        context = {
            **self.admin_site.each_context(request),
            "title": "البيانات",
            "rows": rows,
            "row_count": len(rows),
            "source": source,
            "kpi_total": len(rows),
            "kpi_today": kpi_today,
            "kpi_out": kpi_out,
            "kpi_tanks": kpi_tanks,
        }
        return render(request, "lab/sample_data.html", context)


@admin.register(SampleRequiredTest)
class SampleRequiredTestAdmin(admin.ModelAdmin):
    list_display = ("sample", "test_name", "is_completed")
    list_filter = ("is_completed", "sample__source_type")


@admin.register(SampleTestResult)
class SampleTestResultAdmin(admin.ModelAdmin):
    list_display = ("sample", "test_name", "result", "entered_by", "entered_at")
    list_filter = ("sample__status",)
