import statistics
from decimal import Decimal

from django.contrib import admin
from django.db.models import Prefetch
from django.shortcuts import render
from django.urls import path
from django.utils import timezone

from .models import Sample, SampleGroup, SampleRequiredTest, SampleTestResult
from factory.models import ConformityRule, TankSample, TankSampleResult
from warehousing.raw_materials.models import MaterialSpecification, RawMaterialDelivery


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
            path("data/analytics/", self.admin_site.admin_view(self.sample_analytics), name="lab_sample_analytics"),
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
                    "url": f"/warehousing/raw-materials/chemical-analysis/{sample.pk}/",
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


    def _result_series(self):
        """كل نتيجة مسجلة على أي عينة، مجمّعة حسب الاختبار، مع حدود المواصفة إن وجدت."""
        from django.db.models import Count, Sum
        from warehousing.raw_materials.models import RawMaterialAnalysis

        series = {}

        def bucket(key, name, unit, low, high):
            if key not in series:
                series[key] = {"name": name, "unit": unit or "", "low": low, "high": high, "values": []}
            return series[key]

        tank_rules = {}
        for rule in ConformityRule.objects.filter(test__isnull=False):
            tank_rules.setdefault((rule.plant_id, rule.test_id), (rule.min_value, rule.max_value))

        for result in TankSampleResult.objects.select_related("test", "sample__tank").filter(result__isnull=False):
            low, high = tank_rules.get((result.sample.tank.plant_id, result.test_id), (None, None))
            bucket(("tank", result.test_id), result.test.name, result.test.unit, low, high)["values"].append(float(result.result))

        material_specs = {}
        for spec in MaterialSpecification.objects.filter(is_active=True):
            material_specs[(spec.material_id, spec.test_id)] = (spec.specification_min, spec.specification_max)

        for result in RawMaterialAnalysis.objects.select_related("test", "sample__delivery").filter(result__isnull=False):
            material_id = result.sample.delivery.material_id if result.sample.delivery_id else result.sample.material_id
            low, high = material_specs.get((material_id, result.test_id), (None, None))
            bucket(("delivery", result.test_id), result.test.test_name, getattr(result.test, "unit", ""), low, high)["values"].append(float(result.result))

        stats_rows = []
        for key in sorted(series, key=lambda k: (k[0], series[k]["name"])):
            b = series[key]
            values = b["values"]
            if not values:
                continue
            low = float(b["low"]) if b["low"] is not None else None
            high = float(b["high"]) if b["high"] is not None else None
            below = sum(1 for v in values if low is not None and v < low)
            above = sum(1 for v in values if high is not None and v > high)
            stats_rows.append({
                "source": "تنك" if key[0] == "tank" else "استلام",
                "name": b["name"],
                "unit": b["unit"],
                "n": len(values),
                "mean": statistics.fmean(values),
                "median": statistics.median(values),
                "min": min(values),
                "max": max(values),
                "stdev": statistics.stdev(values) if len(values) > 1 else None,
                "low": low,
                "high": high,
                "below": below,
                "above": above,
                "within": len(values) - below - above if (low is not None or high is not None) else None,
            })
        return stats_rows

    def sample_analytics(self, request):
        """تحليل البيانات: الكميات حسب المواصفة، وإحصاءات النتائج مقابل حدود المواصفة."""
        from django.db.models import Count, Sum

        stats_rows = self._result_series()
        quantity_rows = list(
            RawMaterialDelivery.objects.values("material__material_name", "decision")
            .annotate(tons=Sum("weight_tons"), deliveries=Count("id"))
            .order_by("material__material_name", "decision")
        )
        total_tons = sum((row["tons"] or Decimal("0")) for row in quantity_rows)

        context = {
            **self.admin_site.each_context(request),
            "title": "تحليل البيانات",
            "stats_rows": stats_rows,
            "quantity_rows": quantity_rows,
            "total_tons": total_tons,
            "stats_count": len(stats_rows),
            "spec_count": sum(1 for r in stats_rows if r["low"] is not None or r["high"] is not None),
        }
        return render(request, "lab/sample_analytics.html", context)


@admin.register(SampleRequiredTest)
class SampleRequiredTestAdmin(admin.ModelAdmin):
    list_display = ("sample", "test_name", "is_completed")
    list_filter = ("is_completed", "sample__source_type")


@admin.register(SampleTestResult)
class SampleTestResultAdmin(admin.ModelAdmin):
    list_display = ("sample", "test_name", "result", "entered_by", "entered_at")
    list_filter = ("sample__status",)
