import statistics

from django.contrib import admin
from django.shortcuts import render
from django.urls import path

from .models import NonConformanceReport, ProductPhysicalTest, QualityDecision


@admin.register(QualityDecision)
class QualityDecisionAdmin(admin.ModelAdmin):
    list_display = ("sample", "final_decision", "suggested_decision", "decided_by", "decided_at")
    list_filter = ("final_decision",)
    search_fields = ("sample__sample_code",)
    readonly_fields = ("decided_at",)


@admin.register(ProductPhysicalTest)
class ProductPhysicalTestAdmin(admin.ModelAdmin):
    list_display = ("tested_at", "test", "result", "verdict_label", "subject_type", "subject_label", "plant", "tested_by")
    list_filter = ("plant", "test", "subject_type")
    search_fields = ("tested_by", "subject_label", "notes")

    def verdict_label(self, obj):
        return {"in": "مطابق", "out": "غير مطابق", "unknown": "بدون مواصفة"}[obj.verdict]
    verdict_label.short_description = "الحالة"

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path("data/", self.admin_site.admin_view(self.qc_data), name="qc_physical_data"),
            path("data/analytics/", self.admin_site.admin_view(self.qc_analytics), name="qc_physical_analytics"),
        ]
        return custom + urls

    def qc_data(self, request):
        """البيانات: كل تحليل فيزيائي سجّلته مراقبة الجودة، في ورقة واحدة."""
        rows = ProductPhysicalTest.objects.select_related("test", "subject_material", "subject_product", "plant").all()[:300]
        out_count = sum(1 for row in rows if row.verdict == "out")
        today_count = sum(1 for row in rows if row.tested_at and row.tested_at.date() == __import__("django.utils.timezone", fromlist=["timezone"]).localdate())
        context = {
            **self.admin_site.each_context(request),
            "title": "البيانات",
            "rows": rows,
            "row_count": len(rows),
            "kpi_total": len(rows),
            "kpi_out": out_count,
            "kpi_today": today_count,
        }
        return render(request, "quality_control/physical_data.html", context)

    def qc_analytics(self, request):
        """تحليل البيانات: إحصاءات النتائج مقابل حدود المواصفة، والعدد حسب الحالة."""
        rows = list(ProductPhysicalTest.objects.select_related("test").all())
        by_test = {}
        for row in rows:
            key = row.test_id
            entry = by_test.setdefault(key, {"name": row.test.name, "unit": row.test.unit or "", "values": [], "in": 0, "out": 0, "unknown": 0, "low": row.spec_min, "high": row.spec_max})
            if row.result is not None:
                entry["values"].append(float(row.result))
            entry[row.verdict] += 1

        stats_rows = []
        for entry in by_test.values():
            values = entry["values"]
            if not values:
                continue
            stats_rows.append({
                "name": entry["name"],
                "unit": entry["unit"],
                "n": len(values),
                "mean": statistics.fmean(values),
                "median": statistics.median(values),
                "min": min(values),
                "max": max(values),
                "stdev": statistics.stdev(values) if len(values) > 1 else None,
                "low": entry["low"],
                "high": entry["high"],
                "in": entry["in"],
                "out": entry["out"],
                "unknown": entry["unknown"],
            })
        stats_rows.sort(key=lambda r: r["name"])

        context = {
            **self.admin_site.each_context(request),
            "title": "تحليل البيانات",
            "stats_rows": stats_rows,
            "stats_count": len(stats_rows),
            "total_tests": len(rows),
            "total_out": sum(1 for row in rows if row.verdict == "out"),
        }
        return render(request, "quality_control/physical_analytics.html", context)


@admin.register(NonConformanceReport)
class NonConformanceReportAdmin(admin.ModelAdmin):
    list_display = ("ncr_number", "batch", "quantity_tons", "disposition", "status", "opened_by", "opened_at")
    list_filter = ("status", "disposition")
    search_fields = ("ncr_number", "description")
    readonly_fields = ("ncr_number", "opened_at")
