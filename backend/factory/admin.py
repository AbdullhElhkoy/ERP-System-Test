import json

from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Max
from django.utils import timezone
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import path
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from custom_permissions.admin_mixins import PlantScopedAdminMixin
from .models.plant_proxy import FactoryPlant
from .models.dynamic_fields import FieldDefinition, PackingTypeField
from .services import save_final_product_rows

# استيراد الموديلات بشكل صريح لضمان معرفة Pylance بها وتجنب أخطاء "unknown import symbol"
from . import models

TestDefinition = getattr(models, "TestDefinition", None)
PackingLocation = getattr(models, "PackingLocation", None)
PackingType = getattr(models, "PackingType", None)
ConformityRule = getattr(models, "ConformityRule", None)
SamplingRule = getattr(models, "SamplingRule", None)
Grade = getattr(models, "Grade", None)
ProcessStage = getattr(models, "ProcessStage", None)
ProcessStageTest = getattr(models, "ProcessStageTest", None)
ProcessReading = getattr(models, "ProcessReading", None)
ProcessAnalysisResult = getattr(models, "ProcessAnalysisResult", None)
Tank = getattr(models, "Tank", None)
TankSample = getattr(models, "TankSample", None)
TankSampleResult = getattr(models, "TankSampleResult", None)
OutputPoint = getattr(models, "OutputPoint", None)
OutputPointTest = getattr(models, "OutputPointTest", None)
OutputReading = getattr(models, "OutputReading", None)
OutputAnalysisResult = getattr(models, "OutputAnalysisResult", None)
QualityConformityResult = getattr(models, "QualityConformityResult", None)
PackingEvent = getattr(models, "PackingEvent", None)
PackingConversion = getattr(models, "PackingConversion", None)
PlantLotSetting = getattr(models, "PlantLotSetting", None)
Ton = getattr(models, "Ton", None)
RepresentativeSample = getattr(models, "RepresentativeSample", None)
TonPhysicalResult = getattr(models, "TonPhysicalResult", None)
SampleChemicalResult = getattr(models, "SampleChemicalResult", None)
TonGradeAssignment = getattr(models, "TonGradeAssignment", None)
GradeReason = getattr(models, "GradeReason", None)
RepresentativeGroupSize = getattr(models, "RepresentativeGroupSize", None)
FloorStockBalance = getattr(models, "FloorStockBalance", None)
FloorStockMovement = getattr(models, "FloorStockMovement", None)

User = get_user_model()


@admin.register(models.ProductionSection)
class ProductionSectionAdmin(admin.ModelAdmin):
    """يفتح لوحة الإنتاج مباشرة."""

    def changelist_view(self, request, extra_context=None):
        return redirect("factory:production_hub")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FactoryPlant)
class FactoryPlantAdmin(admin.ModelAdmin):
    list_display = ("plant_name", "enter_button")
    search_fields = ("plant_name",)

    def enter_button(self, obj):
        return format_html(
            '<a class="button" href="{}">Enter Factory</a>',
            f"enter/{obj.pk}/",
        )
    enter_button.short_description = _("Enter Factory")

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path("enter/<int:plant_id>/", self.admin_site.admin_view(self.enter_plant), name="factory_enter_plant"),
            path("dashboard/<int:plant_id>/", self.admin_site.admin_view(self.plant_dashboard), name="factory_plant_dashboard"),
            path("final-product-entry/<int:packing_type_id>/", self.admin_site.admin_view(self.final_product_entry), name="factory_final_product_entry"),
            path("settings/<int:plant_id>/", self.admin_site.admin_view(self.plant_settings), name="factory_plant_settings"),
            path("data-entry/<int:plant_id>/", self.admin_site.admin_view(self.data_entry), name="factory_data_entry"),
            path("data/<int:plant_id>/", self.admin_site.admin_view(self.data), name="factory_data"),
            path("data-packings/<int:packing_type_id>/", self.admin_site.admin_view(self.data_packings), name="factory_data_packings"),
            path("data-reading/<int:reading_id>/", self.admin_site.admin_view(self.data_reading), name="factory_data_reading"),
            path("data-reaction-readings/<int:stage_id>/", self.admin_site.admin_view(self.data_reaction_readings), name="factory_data_reaction_readings"),
            path("data-reaction-reading/<int:reading_id>/", self.admin_site.admin_view(self.data_reaction_reading), name="factory_data_reaction_reading"),
            path("reports/<int:plant_id>/", self.admin_site.admin_view(self.reports), name="factory_reports"),
            path("data-analysis/<int:plant_id>/", self.admin_site.admin_view(self.data_analysis), name="factory_data_analysis"),
            path("tanks/<int:plant_id>/", self.admin_site.admin_view(self.plant_tanks), name="factory_plant_tanks"),
            path("tank/<int:tank_id>/", self.admin_site.admin_view(self.tank_detail), name="factory_tank_detail"),
        ]
        return custom + urls

    def _get_plant_or_redirect(self, request, plant_id):
        plant = FactoryPlant.objects.filter(pk=plant_id).first()
        if not plant:
            self.message_user(request, _("Factory not found"))
            return None, redirect("admin:factory_factoryplant_changelist")
        request.session["factory_current_plant_id"] = plant_id
        return plant, None

    def plant_dashboard(self, request, plant_id):
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error

        from datetime import timedelta
        from decimal import Decimal
        from django.db.models import Sum
        from django.utils import timezone
        from factory.models import (
            ConformityRule, ProcessAnalysisResult, ProcessReading, Ton,
        )

        today = timezone.localdate()
        week_start = today - timedelta(days=6)

        readings_today = ProcessReading.objects.filter(plant=plant, sampled_at__date=today)

        kpi_readings_today = readings_today.count()

        # quality: every analysis result recorded today that has a conformity rule
        rules = {
            r.test_id: r
            for r in ConformityRule.objects.filter(plant=plant, test__isnull=False)
        }
        in_spec = warn = alert = 0
        for res in ProcessAnalysisResult.objects.filter(
            reading__plant=plant, reading__sampled_at__date=today, result__isnull=False
        ).only("test_id", "result"):
            rule = rules.get(res.test_id)
            if not rule:
                continue
            low, high = rule.min_value, rule.max_value
            if (low is not None and res.result < low) or (high is not None and res.result > high):
                alert += 1
            elif low is not None and high is not None and high > low:
                margin = (high - low) * Decimal("0.1")
                if res.result - low <= margin or high - res.result <= margin:
                    warn += 1
                else:
                    in_spec += 1
            else:
                in_spec += 1

        judged = in_spec + warn + alert
        kpi_out_of_spec = alert
        quality_pct = round(in_spec * 100 / judged) if judged else None
        ring_r = 52
        circumference = round(2 * 3.141592653589793 * ring_r, 1)
        ring_dash = round(circumference * (quality_pct or 0) / 100, 1)

        # production: one query feeds both the KPI and the seven-day chart, so
        # "tonnage today" can never disagree with today's bar.
        totals = {
            row["production_date"]: row["total"]
            for row in Ton.objects.filter(
                plant=plant, production_date__gte=week_start, production_date__lte=today
            ).values("production_date").annotate(total=Sum("weight"))
        }
        kpi_tons_today = totals.get(today)
        peak = max([v for v in totals.values() if v] or [Decimal("0")])
        bars = []
        for i in range(7):
            day = week_start + timedelta(days=i)
            weight = totals.get(day)
            bars.append({
                "date": day,
                "weight": weight,
                "height": round(float(weight) * 100 / float(peak)) if weight and peak else 0,
                "label": day.strftime("%a"),
                "is_today": day == today,
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "settings_url": f"/admin/factory/factoryplant/settings/{plant.pk}/",
            "data_entry_url": f"/admin/factory/factoryplant/data-entry/{plant.pk}/",
            "data_url": f"/admin/factory/factoryplant/data/{plant.pk}/",
            "reports_url": f"/admin/factory/factoryplant/reports/{plant.pk}/",
            "data_analysis_url": f"/admin/factory/factoryplant/data-analysis/{plant.pk}/",
            "today": today,
            "kpi_readings_today": kpi_readings_today,
            "kpi_tons_today": kpi_tons_today,
            "kpi_out_of_spec": kpi_out_of_spec,
            "quality_pct": quality_pct,
            "quality_in_spec": in_spec,
            "quality_warn": warn,
            "quality_alert": alert,
            "quality_judged": judged,
            "ring_r": ring_r,
            "ring_circumference": circumference,
            "ring_dash": ring_dash,
            "bars": bars,
            "tons_today": kpi_tons_today,
        }
        return render(request, "factory/plant_dashboard.html", context)

    def plant_settings(self, request, plant_id):
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error

        def admin_url(model, label):
            return f"/admin/factory/{model}/", label

        reaction_groups = [
            admin_url("processstage", _("Reaction Stages")),
            admin_url("tank", _("Tanks")),
        ]
        final_product_groups = [
            admin_url("packingtype", _("Packing Types")),
            admin_url("packinglocation", _("Packing Locations")),
            admin_url("grade", _("Grades")),
            admin_url("gradereason", _("Rejection Reasons (Local / Non-conforming)")),
            admin_url("testdefinition", _("Test Definitions")),
            admin_url("conformityrule", _("Conformity Rules")),
            admin_url("outputpoint", _("Output Points")),
            admin_url("representativegroupsize", _("Representative Sample Group Size")),
            admin_url("plantlotsetting", _("Plant Lot Settings")),
        ]
        final_product_groups.append((
            "/admin/factory/packingtypefield/",
            _("Packing Type Fields"),
        ))
        locked_spec = ("#", _("Specification (disabled)"))
        data_groups = [
            admin_url("outputreading", _("Output Readings")),
            admin_url("ton", _("Tons")),
            admin_url("representativesample", _("Representative Samples")),
            admin_url("tongradeassignment", _("Ton Grade Assignments")),
            admin_url("packingevent", _("Packing Events")),
            admin_url("packingconversion", _("Packing Conversions")),
            admin_url("qualityconformityresult", _("Conformity Results")),
            admin_url("floorstockbalance", _("Floor Stock Balances")),
            admin_url("floorstockmovement", _("Floor Stock Movements")),
            admin_url("processreading", _("Process Readings")),
        ]
        company_groups = [
            ("/admin/factory/fielddefinition/", _("Dynamic Fields Library (Company-wide)")),
        ]

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "reaction_groups": [{"url": u, "title": t} for u, t in reaction_groups],
            "final_product_groups": [
                *[{"url": u, "title": t} for u, t in final_product_groups],
                {"url": locked_spec[0], "title": locked_spec[1], "locked": True},
            ],
            "data_groups": [{"url": u, "title": t} for u, t in data_groups],
            "company_groups": [{"url": u, "title": t} for u, t in company_groups],
        }
        return render(request, "factory/plant_settings.html", context)

    def data_entry(self, request, plant_id):
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error

        reaction_stages = ProcessStage.objects.filter(plant=plant)
        final_product_packing = PackingType.objects.filter(plant=plant)

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "reaction_stages": reaction_stages,
            "final_product_packing": final_product_packing,
            "reaction_url": f"/factory/process-reading/",
        }
        return render(request, "factory/data_entry.html", context)

    def reports(self, request, plant_id):
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error
        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
        }
        return render(request, "factory/reports.html", context)

    def data(self, request, plant_id):
        """البيانات: ورقة واحدة لكل ما يسجله المصنع — قراءات المراحل وتعبئة المنتج النهائي."""
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error

        reaction_stages = ProcessStage.objects.filter(plant=plant)
        final_product_packing = PackingType.objects.filter(plant=plant)

        stage_id = request.GET.get("stage") or ""
        readings = (
            ProcessReading.objects.filter(plant=plant)
            .select_related("stage", "tank")
            .prefetch_related("results__test")
            .order_by("-sampled_at")
        )
        if stage_id.isdigit():
            readings = readings.filter(stage_id=int(stage_id))
        readings = readings[:300]

        rules = {
            rule.test_id: (rule.min_value, rule.max_value)
            for rule in ConformityRule.objects.filter(plant=plant, test__isnull=False)
        }
        reading_rows = []
        out_count = 0
        for reading in readings:
            results = list(reading.results.all())
            out_of_spec = False
            for result in results:
                low_high = rules.get(result.test_id)
                if not low_high or result.result is None:
                    continue
                low, high = low_high
                if (low is not None and result.result < low) or (high is not None and result.result > high):
                    out_of_spec = True
            if out_of_spec:
                out_count += 1
            reading_rows.append({
                "reading": reading,
                "results_text": ", ".join(f"{r.test.name}: {r.result}" for r in results),
                "test_count": len(results),
                "shift_letter": self._reading_shift_letter(reading),
                "tank_code": reading.tank.code if reading.tank_id else "",
                "out_of_spec": out_of_spec,
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "reaction_stages": reaction_stages,
            "final_product_packing": final_product_packing,
            "reading_rows": reading_rows,
            "reading_count": len(reading_rows),
            "out_count": out_count,
            "selected_stage": int(stage_id) if stage_id.isdigit() else None,
        }
        return render(request, "factory/data.html", context)

    def data_packings(self, request, packing_type_id):
        plant = self._current_plant(request)
        if not plant:
            self.message_user(request, _("You must enter a factory first"))
            return redirect("admin:factory_factoryplant_changelist")

        packing_type = PackingType.objects.filter(pk=packing_type_id, plant=plant).first()
        if not packing_type:
            self.message_user(request, _("Packing type not found for this factory"))
            return redirect("admin:factory_data", plant_id=plant.pk)

        readings = (
            OutputReading.objects.filter(plant=plant, packing_type=packing_type)
            .select_related("output_point", "packing_location", "sampled_by", "analyzed_by", "lab_shift_head", "reviewed_by")
            .order_by("-sampled_at")
        )

        reading_summaries = []
        for reading in readings:
            tons = list(reading.tons.all())
            assignments = TonGradeAssignment.objects.filter(ton__in=tons) if tons else []
            grade_text = ""
            if assignments:
                codes = [f"{a.primary_grade.code}" + (f"/{a.secondary_grade.code}" if a.secondary_grade else "") for a in assignments]
                grade_text = ", ".join(sorted(set(codes)))
            reading_summaries.append({
                "reading": reading,
                "ton_count": len(tons),
                "total_weight": sum((t.weight for t in tons), __import__("decimal").Decimal("0")),
                "grade_text": grade_text,
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "packing_type": packing_type,
            "reading_summaries": reading_summaries,
        }
        return render(request, "factory/data_packings.html", context)

    def data_reading(self, request, reading_id):
        plant = self._current_plant(request)
        if not plant:
            self.message_user(request, _("You must enter a factory first"))
            return redirect("admin:factory_factoryplant_changelist")

        reading = OutputReading.objects.filter(pk=reading_id, plant=plant).select_related(
            "output_point", "packing_location", "packing_type", "sampled_by", "analyzed_by", "lab_shift_head", "reviewed_by"
        ).first()
        if not reading:
            self.message_user(request, _("Reading not found"))
            return redirect("admin:factory_data", plant_id=plant.pk)

        from .data_grid import build_reading_grid, save_reading_edits

        if request.method == "POST":
            try:
                payload = json.loads(request.body)
            except json.JSONDecodeError:
                return JsonResponse({"status": "error", "message": _("Invalid data")}, status=400)
            errors = save_reading_edits(plant, reading, payload.get("rows", []), request.user)
            if errors:
                return JsonResponse({"status": "error", "message": "; ".join(errors)}, status=400)
            return JsonResponse({"status": "ok"})

        grid = build_reading_grid(reading)
        users_list = list(User.objects.filter(is_staff=True).values("id", "first_name", "last_name", "username"))
        formatted_users = [
            {
                "id": u["id"],
                "name": f"{u['first_name']} {u['last_name']}".strip() or u["username"]
            } for u in users_list
        ]
        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "packing_type": reading.packing_type,
            "reading": reading,
            "grid": grid,
            "chemical_tests": grid["chemical_tests"],
            "physical_tests": grid["physical_tests"],
            "chemical_tests_json": json.dumps([{"id": t.id, "name": t.name} for t in grid["chemical_tests"]], ensure_ascii=False),
            "physical_tests_json": json.dumps([{"id": t.id, "name": t.name} for t in grid["physical_tests"]], ensure_ascii=False),
            "packing_locations": list(PackingLocation.objects.filter(plant=plant)),
            "shift_choices": ["A", "B", "C", "D"],
            "users": formatted_users,
        }
        return render(request, "factory/data_reading.html", context)

    def data_analysis(self, request, plant_id):
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error
        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
        }
        return render(request, "factory/data_analysis.html", context)

    def plant_tanks(self, request, plant_id):
        """التناكات: كل تناكات المصنع الحالي، وإضافة تنك جديد."""
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error

        if request.method == "POST":
            code = (request.POST.get("code") or "").strip()
            name = (request.POST.get("name") or "").strip()
            if not code:
                self.message_user(request, _("Tank number is required"), level=messages.ERROR)
            elif Tank.objects.filter(plant=plant, code=code).exists():
                self.message_user(request, _("A tank with this number already exists"), level=messages.ERROR)
            else:
                Tank.objects.create(plant=plant, code=code, name=name)
                self.message_user(request, _("Tank added"))
            return redirect("admin:factory_plant_tanks", plant_id=plant.pk)

        tanks = Tank.objects.filter(plant=plant).annotate(
            readings_count=Count("readings", distinct=True),
            samples_count=Count("samples", distinct=True),
        ).order_by("code")

        rows = []
        for tank in tanks:
            last_sample = tank.samples.order_by("-sampled_at").first()
            rows.append({
                "tank": tank,
                "readings_count": tank.readings_count,
                "samples_count": tank.samples_count,
                "last_sample": last_sample,
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "rows": rows,
            "tank_count": len(rows),
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "data_url": f"/admin/factory/factoryplant/data/{plant.pk}/",
        }
        return render(request, "factory/tanks.html", context)

    def tank_detail(self, request, tank_id):
        """تنك واحد: قراءاته وعيناته، وتسجيل عينة جديدة مع نتائجها."""
        plant = self._current_plant(request)
        if not plant:
            self.message_user(request, _("You must enter a factory first"))
            return redirect("admin:factory_factoryplant_changelist")

        tank = Tank.objects.filter(pk=tank_id, plant=plant).first()
        if not tank:
            self.message_user(request, _("Tank not found for this factory"))
            return redirect("admin:factory_plant_tanks", plant_id=plant.pk)

        tests = TestDefinition.objects.filter(
            plant=plant, scopes__contains=[TestDefinition.SCOPE_REACTION]
        ).order_by("id")

        if request.method == "POST":
            try:
                payload = json.loads(request.body)
            except json.JSONDecodeError:
                return JsonResponse({"status": "error", "message": _("Invalid data")}, status=400)

            from django.utils.dateparse import parse_datetime
            from .shift_resolver import resolve_shift_type

            sampled_at = parse_datetime(payload.get("sampled_at") or "") or timezone.now()
            if timezone.is_naive(sampled_at):
                sampled_at = timezone.make_aware(sampled_at, timezone.get_current_timezone())
            next_number = (tank.samples.aggregate(m=Max("sample_number"))["m"] or 0) + 1
            sample = TankSample.objects.create(
                tank=tank,
                sample_number=next_number,
                sampled_at=sampled_at,
                shift=resolve_shift_type(payload.get("shift"), sampled_at.date()),
                sampled_by=(payload.get("sampled_by") or "")[:100],
                notes=payload.get("notes") or "",
            )

            result_map = payload.get("results", {})
            for test in tests:
                val_raw = result_map.get(str(test.pk))
                if val_raw in (None, ""):
                    continue
                try:
                    from decimal import Decimal, InvalidOperation
                    val = Decimal(str(val_raw))
                except (InvalidOperation, ValueError):
                    continue
                TankSampleResult.objects.update_or_create(
                    sample=sample, test=test, defaults={"result": val}
                )
            return JsonResponse({"status": "ok", "sample_id": sample.pk, "sample_number": sample.sample_number})

        readings = (
            ProcessReading.objects.filter(tank=tank)
            .select_related("stage")
            .prefetch_related("results__test")
            .order_by("-sampled_at")[:20]
        )
        reading_rows = []
        for reading in readings:
            reading_rows.append({
                "reading": reading,
                "results_text": ", ".join(f"{r.test.name}: {r.result}" for r in reading.results.all()),
            })

        samples = tank.samples.prefetch_related("results__test").order_by("-sampled_at")[:20]
        sample_rows = []
        for sample in samples:
            sample_rows.append({
                "sample": sample,
                "results_text": ", ".join(f"{r.test.name}: {r.result}" for r in sample.results.all()),
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "tank": tank,
            "tests": tests,
            "reading_rows": reading_rows,
            "sample_rows": sample_rows,
            "shift_choices": ["A", "B", "C", "D"],
            "tanks_url": f"/admin/factory/factoryplant/tanks/{plant.pk}/",
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
        }
        return render(request, "factory/tank_detail.html", context)

    def data_reaction_readings(self, request, stage_id):
        plant = self._current_plant(request)
        if not plant:
            self.message_user(request, _("You must enter a factory first"))
            return redirect("admin:factory_factoryplant_changelist")

        stage = ProcessStage.objects.filter(pk=stage_id, plant=plant).first()
        if not stage:
            self.message_user(request, _("Stage not found for this factory"))
            return redirect("admin:factory_data", plant_id=plant.pk)

        readings = ProcessReading.objects.filter(plant=plant, stage=stage).prefetch_related("results").order_by("-sampled_at")

        reading_summaries = []
        for reading in readings:
            results_text = ", ".join(
                f"{r.test.name}: {r.result}" for r in reading.results.all().select_related("test")
            )
            reading_summaries.append({
                "reading": reading,
                "results_text": results_text,
                "shift_letter": self._reading_shift_letter(reading),
                "tank_code": reading.tank.code if reading.tank_id else "",
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "stage": stage,
            "reading_summaries": reading_summaries,
        }
        return render(request, "factory/data_reaction_readings.html", context)

    def data_reaction_reading(self, request, reading_id):
        plant = self._current_plant(request)
        if not plant:
            self.message_user(request, _("You must enter a factory first"))
            return redirect("admin:factory_factoryplant_changelist")

        reading = ProcessReading.objects.filter(pk=reading_id, plant=plant).select_related("stage").first()
        if not reading:
            self.message_user(request, _("Reading not found"))
            return redirect("admin:factory_data", plant_id=plant.pk)

        tests = TestDefinition.objects.filter(
            plant=plant, scopes__contains=[TestDefinition.SCOPE_REACTION]
        ).order_by("id")

        if request.method == "POST":
            try:
                payload = json.loads(request.body)
            except json.JSONDecodeError:
                return JsonResponse({"status": "error", "message": _("Invalid data")}, status=400)

            notes = payload.get("notes", reading.notes)
            sampled_at_raw = payload.get("sampled_at") or reading.sampled_at.strftime("%Y-%m-%dT%H:%M")
            from django.utils.dateparse import parse_datetime
            parsed = parse_datetime(sampled_at_raw)
            reading.sampled_at = parsed or reading.sampled_at
            reading.notes = notes
            if "shift" in payload:
                from .shift_resolver import resolve_shift_type
                reading.shift = resolve_shift_type(payload.get("shift"), reading.sampled_at.date())
            if "tank_id" in payload:
                tank_id = payload.get("tank_id")
                if tank_id in (None, ""):
                    reading.tank = None
                else:
                    reading.tank = Tank.objects.filter(pk=tank_id, plant=plant).first()
            reading.save()

            result_map = payload.get("results", {})
            for test in tests:
                val_raw = result_map.get(str(test.pk))
                existing = ProcessAnalysisResult.objects.filter(reading=reading, test=test).first()
                if val_raw in (None, ""):
                    if existing:
                        existing.delete()
                    continue
                try:
                    from decimal import Decimal, InvalidOperation
                    val = Decimal(str(val_raw))
                    ProcessAnalysisResult.objects.update_or_create(
                        reading=reading, test=test, defaults={"result": val}
                    )
                except (InvalidOperation, ValueError):
                    continue

            return JsonResponse({"status": "ok"})

        results = {
            r.test_id: (str(r.result) if r.result is not None else "")
            for r in ProcessAnalysisResult.objects.filter(reading=reading).select_related("test")
        }

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "dashboard_url": f"/admin/factory/factoryplant/dashboard/{plant.pk}/",
            "reading": reading,
            "tests": tests,
            "results": results,
            "shift_choices": ["A", "B", "C", "D"],
            "current_shift": self._reading_shift_letter(reading),
            "tanks": Tank.objects.filter(plant=plant, is_active=True).order_by("code"),
            "tests_json": json.dumps([{"id": t.id, "name": t.name, "unit": t.unit or ""} for t in tests], ensure_ascii=False),
        }
        return render(request, "factory/data_reaction_reading.html", context)

    def _reading_shift_letter(self, reading):
        if not reading.shift_id:
            return ""
        from .shift_resolver import resolve_group_letter
        return resolve_group_letter(reading.shift, reading.sampled_at.date())

    def enter_plant(self, request, plant_id):
        plant, error = self._get_plant_or_redirect(request, plant_id)
        if error:
            return error
        self.message_user(request, _("Entered factory: %(name)s") % {"name": plant.plant_name})
        next_url = request.GET.get("next") or request.POST.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            return redirect(next_url)
        return redirect("admin:factory_plant_dashboard", plant_id=plant.pk)

    def _current_plant(self, request):
        plant_id = request.session.get("factory_current_plant_id")
        if not plant_id:
            return None
        return FactoryPlant.objects.filter(pk=plant_id).first()

    def final_product_entry(self, request, packing_type_id):
        plant = self._current_plant(request)
        if not plant:
            self.message_user(request, _("You must enter a factory first"))
            return redirect("admin:factory_factoryplant_changelist")

        packing_type = PackingType.objects.filter(pk=packing_type_id, plant=plant).first()
        if not packing_type:
            self.message_user(request, _("Packing type not found for this factory"))
            return redirect("admin:factory_factoryplant_changelist")

        if request.method == "POST":
            return self._save_final_product_entry(request, plant, packing_type)

        chemical_tests = TestDefinition.objects.filter(plant=plant, category="chemical", scopes__contains=[TestDefinition.SCOPE_FINAL_PRODUCT])
        physical_tests = TestDefinition.objects.filter(plant=plant, category="physical", scopes__contains=[TestDefinition.SCOPE_FINAL_PRODUCT])
        grades = Grade.objects.filter(plant=plant, is_active=True)
        primary_grades = grades.filter(grade_type=Grade.TYPE_PRIMARY)
        secondary_grades = grades.filter(grade_type=Grade.TYPE_SECONDARY)
        
        local_reasons = GradeReason.objects.filter(plant=plant, reason_type="local")
        non_conforming_reasons = GradeReason.objects.filter(plant=plant, reason_type="non_conforming")

        lot_setting, _ = PlantLotSetting.objects.get_or_create(plant=plant)
        group_size_setting = RepresentativeGroupSize.objects.filter(plant=plant, packing_type=packing_type).first()
        default_group_size = group_size_setting.default_group_size if group_size_setting else 4

        users_list = list(User.objects.filter(is_staff=True).values("id", "first_name", "last_name", "username"))
        formatted_users = [
            {
                "id": u["id"], 
                "name": f"{u['first_name']} {u['last_name']}".strip() or u["username"]
            } for u in users_list
        ]

        locations = PackingLocation.objects.filter(plant=plant)

        dynamic_fields_list = []
        configs = PackingTypeField.objects.filter(packing_type=packing_type, field__is_active=True).select_related("field")
        for cfg in configs:
            f = cfg.field
            dynamic_fields_list.append({
                "id": f.id,
                "key": f.key,
                "name": f.name,
                "field_type": f.field_type,
                "unit": f.unit,
                "choices": f.choices or [],
                "is_required": cfg.is_required,
            })

        context = {
            **self.admin_site.each_context(request),
            "plant": plant,
            "packing_type": packing_type,
            "packing_type_id": packing_type.pk,            "chemical_tests": chemical_tests,
            "physical_tests": physical_tests,
            "grades": grades,
            "chemical_tests_json": [{"id": getattr(t, "pk", getattr(t, "id", None)), "name": t.name} for t in chemical_tests],
            "physical_tests_json": [{"id": getattr(t, "pk", getattr(t, "id", None)), "name": t.name} for t in physical_tests],
            "primary_grades_json": [
                {
                    "id": getattr(g, "pk", getattr(g, "id", None)),
                    "code": g.code,
                }
                for g in primary_grades
            ],
            "secondary_grades_json": [
                {
                    "id": getattr(g, "pk", getattr(g, "id", None)),
                    "code": g.code,
                }
                for g in secondary_grades
            ],
            "grades_json": [
                {
                    "id": getattr(g, "pk", getattr(g, "id", None)),
                    "code": g.code,
                    "grade_type": g.grade_type,
                }
                for g in grades
            ],
            "local_reasons_json": [{"id": getattr(r, "pk", getattr(r, "id", None)), "text": r.text} for r in local_reasons],
            "non_conforming_reasons_json": [{"id": getattr(r, "pk", getattr(r, "id", None)), "text": r.text} for r in non_conforming_reasons],
            "users_json": formatted_users,
            "packing_locations_json": [{"id": getattr(l, "pk", getattr(l, "id", None)), "name": l.name} for l in locations],
            "dynamic_fields_json": dynamic_fields_list,
            "shift_choices": ["A", "B", "C", "D"],
            "next_cycle": lot_setting.current_cycle,
            "next_sequence": lot_setting.current_sequence + 1,
            "default_group_size": default_group_size,
        }
        return render(request, "factory/final_product_entry.html", context)

    def _save_final_product_entry(self, request, plant, packing_type):
        try:
            payload = json.loads(request.body)
        except (ValueError, json.JSONDecodeError):
            return JsonResponse({"status": "error", "message": _("Invalid data")}, status=400)
        rows = payload.get("rows", [])
        try:
            saved_count = save_final_product_rows(plant, packing_type, rows, request.user)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return JsonResponse({"status": "error", "message": _("An error occurred while saving: %(error)s") % {"error": e}}, status=500)
        return JsonResponse({"status": "ok", "rows_saved": saved_count})


class TestDefinitionForm(forms.ModelForm):
    scopes = forms.MultipleChoiceField(
        choices=TestDefinition.SCOPE_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label=_("Scopes"),
    )

    class Meta:
        model = TestDefinition
        fields = "__all__"


@admin.register(TestDefinition)
class TestDefinitionAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("name", "plant", "category", "scopes_display", "unit")
    list_filter = ("plant", "category")
    form = TestDefinitionForm
    fieldsets = (
        (None, {"fields": ("plant", "name", "category", "unit")}),
        (_("Scopes (multiple selection)"), {"fields": ("scopes",), "classes": ("wide",)}),
    )


@admin.register(PackingLocation)
class PackingLocationAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("name", "plant")
    list_filter = ("plant",)

@admin.register(PackingType)
class PackingTypeAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("name", "plant")
    list_filter = ("plant",)


@admin.register(ConformityRule)
class ConformityRuleAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("name", "plant", "quality_grade")
    list_filter = ("plant", "quality_grade")


@admin.register(Grade)
class GradeAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("code", "grade_type", "is_active", "plant")
    list_filter = ("plant", "grade_type", "is_active")
    list_editable = ("is_active",)
    search_fields = ("code",)


class ProcessStageTestInline(admin.TabularInline):
    model = ProcessStageTest
    extra = 1

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        if obj is not None:
            formset.form.base_fields["test"].queryset = TestDefinition.objects.filter(
                plant=obj.plant, scopes__contains=[TestDefinition.SCOPE_REACTION]
            )
        return formset


@admin.register(ProcessStage)
class ProcessStageAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("order", "name", "code", "test_count", "is_active", "plant")
    list_display_links = ("name",)
    list_editable = ("order", "is_active")
    list_filter = ("plant", "is_active")
    ordering = ("plant", "order", "pk")
    inlines = [ProcessStageTestInline]

    def test_count(self, obj):
        return obj.stage_tests.count()
    test_count.short_description = _("Number of Tests")


class ProcessAnalysisResultInline(admin.TabularInline):
    model = ProcessAnalysisResult
    extra = 0


@admin.register(ProcessReading)
class ProcessReadingAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("stage", "tank", "plant", "sampled_at")
    list_filter = ("plant", "stage", "tank")
    inlines = [ProcessAnalysisResultInline]


class TankSampleResultInline(admin.TabularInline):
    model = TankSampleResult
    extra = 0


@admin.register(Tank)
class TankAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("code", "name", "plant", "is_active")
    list_filter = ("plant", "is_active")
    search_fields = ("code", "name")


@admin.register(TankSample)
class TankSampleAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "tank__plant"
    list_display = ("tank", "sample_number", "sampled_at", "shift", "sampled_by")
    list_filter = ("tank__plant", "tank")
    inlines = [TankSampleResultInline]


@admin.register(TankSampleResult)
class TankSampleResultAdmin(admin.ModelAdmin):
    list_display = ("sample", "test", "result")


class OutputPointTestInline(admin.TabularInline):
    model = OutputPointTest
    extra = 1


@admin.register(OutputPoint)
class OutputPointAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("code", "name", "plant")
    list_filter = ("plant",)
    inlines = [OutputPointTestInline]


class OutputAnalysisResultInline(admin.TabularInline):
    model = OutputAnalysisResult
    extra = 0


@admin.register(OutputReading)
class OutputReadingAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("sample_code", "output_point", "plant", "sampled_at", "shift", "packing_location", "packing_type")
    list_filter = ("plant", "output_point", "shift")
    inlines = [OutputAnalysisResultInline]


@admin.register(QualityConformityResult)
class QualityConformityResultAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "reading__plant"
    list_display = ("reading", "conformity_rule", "grade", "quality_grade")
    list_filter = ("quality_grade",)

    def plant(self, obj):
        return obj.reading.plant if obj.reading else None
    plant.short_description = _("Factory")


@admin.register(PackingEvent)
class PackingEventAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("output_reading", "packing_type", "quantity", "unit", "packed_at")
    list_filter = ("plant", "packing_type")


@admin.register(PackingConversion)
class PackingConversionAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("source_event", "target_packing_type", "quantity", "unit", "converted_at")
    list_filter = ("plant", "target_packing_type")


@admin.register(PlantLotSetting)
class PlantLotSettingAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("plant", "lot_mode", "sampling_department", "current_cycle", "current_sequence", "reset_threshold")
    list_filter = ("plant", "lot_mode")


class TonPhysicalResultInline(admin.TabularInline):
    model = TonPhysicalResult
    extra = 0


@admin.register(Ton)
class TonAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("code", "plant", "cycle_number", "sequence_number", "weight", "production_date", "production_shift")
    list_filter = ("plant", "production_date")
    readonly_fields = ("code", "cycle_number", "sequence_number")
    inlines = [TonPhysicalResultInline]


class SampleChemicalResultInline(admin.TabularInline):
    model = SampleChemicalResult
    extra = 0


@admin.register(RepresentativeSample)
class RepresentativeSampleAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("code", "plant", "cycle_number", "weight", "created_at")
    list_filter = ("plant",)
    filter_horizontal = ("tons",)
    readonly_fields = ("code", "weight")
    inlines = [SampleChemicalResultInline]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.refresh_derived_fields()


@admin.register(TonGradeAssignment)
class TonGradeAssignmentAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "ton__plant"
    list_display = ("ton", "primary_grade", "secondary_grade", "reason", "assigned_by", "assigned_at")
    list_filter = ("primary_grade", "secondary_grade", "reason")
    readonly_fields = ("assigned_by", "assigned_at")

    def plant(self, obj):
        return obj.ton.plant if obj.ton else None
    plant.short_description = _("Factory")

    def save_model(self, request, obj, form, change):
        if not obj.pk:
            obj.assigned_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(GradeReason)
class GradeReasonAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("text", "reason_type", "plant")
    list_filter = ("plant", "reason_type")


@admin.register(RepresentativeGroupSize)
class RepresentativeGroupSizeAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("plant", "packing_type", "default_group_size")
    list_filter = ("plant", "packing_type")


@admin.register(FieldDefinition)
class FieldDefinitionAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "field_type", "category", "unit", "is_active")
    list_filter = ("category", "field_type", "is_active")
    search_fields = ("name", "key")
    prepopulated_fields = {"key": ("name",)}


@admin.register(PackingTypeField)
class PackingTypeFieldAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "packing_type__plant"
    list_display = ("packing_type", "field", "order", "is_required")
    list_filter = ("packing_type", "field__category")


@admin.register(FloorStockBalance)
class FloorStockBalanceAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("plant", "grade", "status", "quantity", "updated_at")
    list_filter = ("plant", "grade", "status")
    readonly_fields = ("quantity", "updated_at")


@admin.register(FloorStockMovement)
class FloorStockMovementAdmin(PlantScopedAdminMixin, admin.ModelAdmin):
    plant_lookup_field = "plant"
    list_display = ("plant", "grade", "status", "movement_type", "quantity", "ton", "occurred_at")
    list_filter = ("plant", "grade", "status", "movement_type")
    search_fields = ("ton__code",)

@admin.register(models.QualityBatch)
class QualityBatchAdmin(admin.ModelAdmin):
    list_display = ("batch_code", "plant", "product", "grade", "packing_type", "quantity_tons", "status", "approved_at")
    list_filter = ("status", "plant")
    search_fields = ("batch_code",)
    readonly_fields = ("batch_code", "allocated_tons_display", "available_tons_display")
    fields = (
        "batch_code", "production_batch", "plant", "product", "grade", "packing_type",
        "quantity_tons", "status", "approved_at", "approved_by", "notes",
        "allocated_tons_display", "available_tons_display",
    )

    @admin.display(description="متخصّص (طن)")
    def allocated_tons_display(self, obj):
        return obj.allocated_tons if obj.pk else 0

    @admin.display(description="متاح (طن)")
    def available_tons_display(self, obj):
        return obj.available_tons if obj.pk else 0


@admin.register(SamplingRule)
class SamplingRuleAdmin(admin.ModelAdmin):
    list_display = ("plant", "packing_type", "units_per_sample", "updated_at")
    list_filter = ("plant",)
    list_editable = ("units_per_sample",)
