import json
from decimal import Decimal

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from plants.models import Plant

from warehousing.raw_materials.models import (
    Material,
    Supplier,
    MaterialStorage,
    RawMaterialDelivery,
    InventoryTransaction,
    RawMaterialSample,
    RawMaterialAnalysis,
    MaterialTest,
    MaterialSpecification,
)
from warehousing.spare_parts.models import SparePartItem, SparePartStockBalance
from warehousing.packaging.models import PackagingMaterial, PackagingStockBalance
from finished_products.models import Product as FinishedProduct, StockBalance as FinishedStockBalance
from .services import (
    save_delivery_rows,
    save_delivery_edits,
    delivery_row_data,
)
from warehousing.raw_materials.services import record_inventory_movement, issue_inventory, adjust_inventory


def _admin_context(request, **extra):
    context = admin.site.each_context(request)
    context.update(extra)
    return context


@staff_member_required
def warehousing_hub(request):
    """Main Warehousing hub — 4 sections: Raw Materials, Spare Parts, Final Products, Packaging."""
    context = _admin_context(
        request,
        title=_("Warehousing"),
        raw_materials_url=reverse("warehousing:raw_materials_hub"),
        spare_parts_url=reverse("warehousing:spare_parts"),
        final_products_url=reverse("warehousing:final_product"),
        packaging_url=reverse("warehousing:packaging_materials"),
    )
    return render(request, "warehousing/warehousing_hub.html", context)


def _warehouse_stock():
    """Stock is held by the warehouse: balance per material + storage, no plant."""
    storages = (
        MaterialStorage.objects.filter(is_active=True)
        .select_related("material")
        .order_by("material__material_name", "storage_name")
    )
    rows = []
    totals = {}
    for storage in storages:
        balance = storage.current_balance
        rows.append(
            {
                "material": storage.material.material_name,
                "storage": storage.storage_name,
                "balance": balance,
            }
        )
        key = storage.material.material_name
        totals[key] = totals.get(key, Decimal("0")) + balance
    return rows, sorted(totals.items())


@staff_member_required
def raw_materials_hub(request):
    """Raw Materials hub — 5-card layout matching Factory dashboard."""
    stock_rows, stock_totals = _warehouse_stock()

    context = _admin_context(
        request,
        title="Raw Materials",
        stock_rows=stock_rows,
        stock_totals=stock_totals,
        settings_url=reverse("warehousing:warehousing_settings"),
        data_entry_url=reverse("warehousing:delivery_entry"),
        data_url=reverse("warehousing:deliveries_data"),
        reports_url=reverse("warehousing:deliveries_reports"),
        data_analysis_url=reverse("warehousing:deliveries_analysis"),
    )
    return render(request, "warehousing/raw_materials_hub.html", context)


@staff_member_required
def warehousing_settings(request):
    """Settings page — grouped admin links for managing materials, suppliers, tests, etc."""

    def _link(model, title):
        return {"url": reverse(f"admin:raw_materials_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title="Warehousing Settings",
        hub_url=reverse("warehousing:raw_materials_hub"),
        materials_groups=[
            _link("material", "Materials"),
            _link("supplier", "Suppliers"),
        ],
        tests_groups=[
            _link("materialtest", "Material Tests"),
            _link("materialspecification", "Material Specifications"),
        ],
        storage_groups=[
            _link("materialstorage", "Material Storages"),
            _link("inventorytransaction", "Inventory Transactions"),
            _link("rawmateriallot", "Raw Material Lots"),
            _link("rawmaterialsample", "Raw Material Samples"),
            _link("rawmaterialanalysis", "Raw Material Analysis"),
        ],
        company_groups=[],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def coming_soon(request, section_name):
    context = _admin_context(
        request,
        title=section_name,
        section_name=section_name,
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def delivery_entry(request):
    """Delivery entry sheet — receipts are warehouse-level, no plant involved."""
    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "Invalid data"}, status=400)
        saved, errors = save_delivery_rows(payload.get("rows", []), request.user)
        if errors:
            return JsonResponse({"status": "error", "message": "; ".join(errors)}, status=400)
        return JsonResponse({"status": "ok", "rows_saved": saved})

    materials = Material.objects.filter(is_active=True).order_by("material_name")
    suppliers = Supplier.objects.filter(is_active=True).order_by("supplier_name")
    storages = MaterialStorage.objects.filter(is_active=True)

    context = _admin_context(
        request,
        title="Delivery Entry",
        materials_json=list(materials.values("id", "material_name")),
        suppliers_json=list(suppliers.values("id", "supplier_name")),
        storages_json=list(storages.values("id", "material_id", "storage_name")),
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/delivery_entry.html", context)


@staff_member_required
def deliveries_data(request):
    """List of previous deliveries — warehouse-level (same layout as Factory data page)."""
    deliveries = (
        RawMaterialDelivery.objects.select_related("material", "supplier", "storage")
        .order_by("-arrived_at")
    )
    context = _admin_context(
        request,
        title="Deliveries Data",
        deliveries=deliveries,
        hub_url=reverse("warehousing:raw_materials_hub"),
        data_entry_url=reverse("warehousing:delivery_entry"),
    )
    return render(request, "warehousing/data.html", context)


@staff_member_required
def delivery_edit(request, delivery_id):
    """View/edit a single delivery (no creation from here)."""
    delivery = RawMaterialDelivery.objects.filter(pk=delivery_id).first()
    if not delivery:
        return redirect("warehousing:deliveries_data")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "Invalid data"}, status=400)
        errors = save_delivery_edits(payload.get("rows", []), request.user)
        if errors:
            return JsonResponse({"status": "error", "message": "; ".join(errors)}, status=400)
        return JsonResponse({"status": "ok"})

    materials = Material.objects.filter(is_active=True).order_by("material_name")
    suppliers = Supplier.objects.filter(is_active=True).order_by("supplier_name")
    storages = MaterialStorage.objects.filter(is_active=True)

    context = _admin_context(
        request,
        title="Edit Delivery - " + delivery.material.material_name,
        row=delivery_row_data(delivery),
        materials_json=list(materials.values("id", "material_name")),
        suppliers_json=list(suppliers.values("id", "supplier_name")),
        storages_json=list(storages.values("id", "material_id", "storage_name")),
        data_url=reverse("warehousing:deliveries_data"),
    )
    return render(request, "warehousing/delivery_edit.html", context)


@staff_member_required
def deliveries_reports(request):
    """Reports — ready for future implementation."""
    context = _admin_context(
        request,
        title="Delivery Reports",
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def deliveries_analysis(request):
    """Data Analysis — ready for future implementation."""
    context = _admin_context(
        request,
        title="Delivery Data Analysis",
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


# ── Raw Materials — New Features ────────────────────────────

@staff_member_required
def analysis1_entry(request):
    """تحليل أولي — قبل الوزن. المستخدم يدخل رقم الشاحنة ويشوف بيانات الشحنة."""
    deliveries = RawMaterialDelivery.objects.filter(
        decision=RawMaterialDelivery.DECISION_ACCEPTED
    ).select_related("material", "supplier", "storage").order_by("-arrived_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        delivery_id = payload.get("delivery_id")
        test_results = payload.get("test_results", [])

        delivery = RawMaterialDelivery.objects.filter(pk=delivery_id).first()
        if not delivery:
            return JsonResponse({"status": "error", "message": "الشحنة غير موجودة"}, status=404)

        sample = RawMaterialSample.objects.create(
            sample_stage=RawMaterialSample.STAGE_RECEIPT,
            material=delivery.material,
            delivery=delivery,
            sample_number=RawMaterialSample.objects.filter(
                material=delivery.material, sample_stage=RawMaterialSample.STAGE_RECEIPT
            ).count() + 1,
            sampled_at=timezone.now(),
            sampled_by=str(request.user),
            user=request.user,
            notes=payload.get("notes", ""),
        )

        for tr in test_results:
            test = MaterialTest.objects.filter(pk=tr.get("test_id")).first()
            if test:
                RawMaterialAnalysis.objects.create(
                    sample=sample,
                    test=test,
                    result=tr.get("result"),
                    remarks=tr.get("remarks", ""),
                )

        return JsonResponse({"status": "ok", "sample_id": sample.pk})

    delivery_json = list(
        deliveries.values("id", "vehicle_number", "weight_tons", "material__material_name", "supplier__supplier_name")
    )
    tests_json = list(MaterialTest.objects.values("id", "test_name", "unit"))

    context = _admin_context(
        request,
        title="تحليل أولي",
        deliveries_json=delivery_json,
        tests_json=tests_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/analysis1_entry.html", context)


@staff_member_required
def chemical_analysis(request, sample_id=None):
    """تحليل كيميائي — إدخال نتائج الاختبارات لعينة."""
    sample = None
    if sample_id:
        sample = RawMaterialSample.objects.filter(pk=sample_id).select_related(
            "material", "delivery", "delivery__supplier"
        ).first()
        if not sample:
            return redirect("warehousing:raw_materials_hub")

    samples = RawMaterialSample.objects.select_related(
        "material", "delivery"
    ).order_by("-sampled_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        sid = payload.get("sample_id")
        test_results = payload.get("test_results", [])

        target = RawMaterialSample.objects.filter(pk=sid).first()
        if not target:
            return JsonResponse({"status": "error", "message": "العينة غير موجودة"}, status=404)

        for tr in test_results:
            test = MaterialTest.objects.filter(pk=tr.get("test_id")).first()
            if test:
                RawMaterialAnalysis.objects.update_or_create(
                    sample=target,
                    test=test,
                    defaults={
                        "result": tr.get("result"),
                        "remarks": tr.get("remarks", ""),
                    },
                )

        return JsonResponse({"status": "ok"})

    samples_json = list(
        samples.values("id", "material__material_name", "sample_stage", "sample_number", "sampled_at")
    )
    tests_json = list(MaterialTest.objects.all().values("id", "test_name", "unit"))
    sample_details_json = None
    if sample:
        existing = list(sample.analyses.select_related("test").values("test_id", "result", "remarks"))
        sample_details_json = {
            "sample_id": sample.pk,
            "material": sample.material.material_name,
            "stage": sample.get_sample_stage_display(),
            "results": existing,
        }

    context = _admin_context(
        request,
        title="تحليل كيميائي",
        samples_json=samples_json,
        tests_json=tests_json,
        sample_details_json=sample_details_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/chemical_analysis.html", context)


@staff_member_required
def weighing_entry(request):
    """وزن الشحنة — تسجيل الوزن الفعلي واختيار المخزن وتحديث المخزون تلقائياً.

    الوزن جزء من الاستلام، فالمخزون على مستوى المخزن وليس المصنع.
    """
    deliveries = RawMaterialDelivery.objects.filter(
        decision=RawMaterialDelivery.DECISION_ACCEPTED
    ).select_related("material", "storage").order_by("-arrived_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        delivery_id = payload.get("delivery_id")
        actual_weight = payload.get("actual_weight")
        storage_id = payload.get("storage_id")

        if not all([delivery_id, actual_weight, storage_id]):
            return JsonResponse({"status": "error", "message": "لازم تكمل كل الحقول"}, status=400)

        from decimal import Decimal as D
        try:
            actual_weight = D(str(actual_weight))
        except (ValueError, TypeError):
            return JsonResponse({"status": "error", "message": "الوزن غير صحيح"}, status=400)

        delivery = RawMaterialDelivery.objects.filter(pk=delivery_id).first()
        if not delivery:
            return JsonResponse({"status": "error", "message": "الشحنة غير موجودة"}, status=404)

        storage = MaterialStorage.objects.filter(pk=storage_id).first()
        if not storage:
            return JsonResponse({"status": "error", "message": "المخزن غير موجود"}, status=404)

        record_inventory_movement(
            user=request.user,
            material=delivery.material,
            plant=None,
            storage=storage,
            movement_type=InventoryTransaction.MOVEMENT_IN,
            quantity_tons=actual_weight,
            notes=f"وزن فعلي للشحنة {delivery.vehicle_number}",
            reference_delivery=delivery,
        )

        return JsonResponse({"status": "ok"})

    deliveries_json = list(
        deliveries.values("id", "vehicle_number", "weight_tons", "material__material_name", "material_id")
    )
    storages_json = list(
        MaterialStorage.objects.filter(is_active=True).values("id", "material_id", "storage_name")
    )

    context = _admin_context(
        request,
        title="وزن الشحنات",
        deliveries_json=deliveries_json,
        storages_json=storages_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/weighing_entry.html", context)


@staff_member_required
def issue_entry(request):
    """صرف وتسوية المواد الخام.

    الصرف هو الحركة الوحيدة المرتبطة بمصنع (المصنع المستلم)؛ التسوية على مستوى المخزن.
    """
    storages = MaterialStorage.objects.filter(
        is_active=True
    ).select_related("material").order_by("material__material_name")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        movement_type = payload.get("movement_type")
        storage_id = payload.get("storage_id")
        quantity = payload.get("quantity_tons")
        notes = payload.get("notes", "")
        factory_plant_id = payload.get("factory_plant_id")

        from decimal import Decimal as D
        try:
            quantity = D(str(quantity))
        except (ValueError, TypeError):
            return JsonResponse({"status": "error", "message": "الكمية غير صحيحة"}, status=400)

        storage = MaterialStorage.objects.filter(pk=storage_id).first()
        if not storage:
            return JsonResponse({"status": "error", "message": "المخزن غير موجود"}, status=404)

        try:
            if movement_type == InventoryTransaction.MOVEMENT_OUT:
                if not factory_plant_id:
                    return JsonResponse({"status": "error", "message": "لازم تحدد المصنع المستلم"}, status=400)
                target_plant = Plant.objects.filter(pk=factory_plant_id).first()
                if not target_plant:
                    return JsonResponse({"status": "error", "message": "المصنع غير موجود"}, status=404)
                issue_inventory(
                    user=request.user,
                    material=storage.material,
                    plant=target_plant,
                    storage=storage,
                    quantity_tons=quantity,
                    notes=notes,
                )
            elif movement_type == InventoryTransaction.MOVEMENT_ADJUSTMENT:
                adjust_inventory(
                    user=request.user,
                    material=storage.material,
                    plant=None,
                    storage=storage,
                    quantity_tons=quantity,
                    notes=notes,
                )
            else:
                return JsonResponse({"status": "error", "message": "نوع الحركة غير صحيح"}, status=400)
        except ValueError as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)

        return JsonResponse({"status": "ok"})

    storages_json = [
        {
            "id": st.pk,
            "material_id": st.material_id,
            "storage_name": st.storage_name,
            "material__material_name": st.material.material_name,
            "balance": str(st.current_balance),
        }
        for st in storages
    ]
    factories_json = [{"id": p.pk, "plant_name": p.plant_name} for p in Plant.objects.all().order_by("plant_name")]
    recent_issues = (
        InventoryTransaction.objects.filter(
            movement_type=InventoryTransaction.MOVEMENT_OUT, plant__isnull=False
        )
        .select_related("material", "plant", "storage")
        .order_by("-transaction_date")[:12]
    )

    context = _admin_context(
        request,
        title="صرف وتسوية المواد",
        storages_json=storages_json,
        factories_json=factories_json,
        recent_issues=recent_issues,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/issue_entry.html", context)


@staff_member_required
def analysis2_entry(request):
    """تحليل ثاني — عينات متعددة المراحل (قبل/بعد الطحن)."""
    samples = RawMaterialSample.objects.select_related(
        "material", "delivery"
    ).order_by("-sampled_at")

    materials = Material.objects.filter(is_active=True).order_by("material_name")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        material_id = payload.get("material_id")
        stage = payload.get("stage")
        test_results = payload.get("test_results", [])
        notes = payload.get("notes", "")

        if not material_id or not stage:
            return JsonResponse({"status": "error", "message": "لازم تختار المادة والمرحلة"}, status=400)

        material = Material.objects.filter(pk=material_id).first()
        if not material:
            return JsonResponse({"status": "error", "message": "الخام غير موجودة"}, status=404)

        next_num = RawMaterialSample.objects.filter(
            material=material, sample_stage=stage
        ).count() + 1

        sample = RawMaterialSample.objects.create(
            sample_stage=stage,
            material=material,
            sample_number=next_num,
            sampled_at=timezone.now(),
            sampled_by=str(request.user),
            user=request.user,
            notes=notes,
        )

        for tr in test_results:
            test = MaterialTest.objects.filter(pk=tr.get("test_id")).first()
            if test:
                RawMaterialAnalysis.objects.create(
                    sample=sample,
                    test=test,
                    result=tr.get("result"),
                    remarks=tr.get("remarks", ""),
                )

        return JsonResponse({"status": "ok", "sample_id": sample.pk})

    materials_json = list(materials.values("id", "material_name"))
    tests_json = list(MaterialTest.objects.all().values("id", "test_name", "unit"))
    samples_json = list(
        samples.values("id", "material__material_name", "sample_stage", "sample_number", "sampled_at", "sampled_by")
    )

    context = _admin_context(
        request,
        title="تحليل ثاني",
        materials_json=materials_json,
        tests_json=tests_json,
        samples_json=samples_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/analysis2_entry.html", context)


# ── Spare Parts ──────────────────────────────────────────────

@staff_member_required
def spare_parts_hub(request):
    context = _admin_context(
        request,
        title=_("Spare Parts"),
        settings_url=reverse("warehousing:spare_parts_settings"),
        data_url=reverse("warehousing:spare_parts_data"),
        reports_url=reverse("warehousing:spare_parts_reports"),
        data_analysis_url=reverse("warehousing:spare_parts_analysis"),
    )
    return render(request, "warehousing/spare_parts_hub.html", context)


@staff_member_required
def spare_parts_settings(request):
    def _link(model, title):
        return {"url": reverse(f"admin:spare_parts_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title=_("Spare Parts Settings"),
        hub_url=reverse("warehousing:spare_parts_hub"),
        items_groups=[
            _link("sparepartitem", _("Spare Part Items")),
        ],
        transactions_groups=[
            _link("sparepartstocktransaction", _("Stock Transactions")),
            _link("receivingvoucher", _("Receiving Vouchers")),
            _link("issuevoucher", _("Issue Vouchers")),
        ],
        stock_groups=[
            _link("sparepartstockbalance", _("Stock Balances")),
            _link("stockcount", _("Stock Counts")),
        ],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def spare_parts_data(request):
    items = SparePartItem.objects.all().order_by("item_name")
    balances = {
        b.item_id: b for b in SparePartStockBalance.objects.select_related("item").all()
    }
    rows = []
    for item in items:
        bal = balances.get(item.pk)
        rows.append({
            "item": item,
            "total_stock": bal.total_stock if bal else 0,
            "available": bal.available if bal else 0,
            "on_loan": bal.on_loan if bal else 0,
            "in_maintenance": bal.in_maintenance if bal else 0,
        })
    context = _admin_context(
        request,
        title=_("Spare Parts Data"),
        rows=rows,
        hub_url=reverse("warehousing:spare_parts_hub"),
    )
    return render(request, "warehousing/spare_parts_data.html", context)


@staff_member_required
def spare_parts_reports(request):
    context = _admin_context(
        request,
        title=_("Spare Parts Reports"),
        hub_url=reverse("warehousing:spare_parts_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def spare_parts_analysis(request):
    context = _admin_context(
        request,
        title=_("Spare Parts Analysis"),
        hub_url=reverse("warehousing:spare_parts_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


# ── Packaging Materials ──────────────────────────────────────

@staff_member_required
def packaging_hub(request):
    context = _admin_context(
        request,
        title=_("Packaging Materials"),
        settings_url=reverse("warehousing:packaging_settings"),
        data_url=reverse("warehousing:packaging_data"),
        reports_url=reverse("warehousing:packaging_reports"),
        data_analysis_url=reverse("warehousing:packaging_analysis"),
    )
    return render(request, "warehousing/packaging_hub.html", context)


@staff_member_required
def packaging_settings(request):
    def _link(model, title):
        return {"url": reverse(f"admin:packaging_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title=_("Packaging Settings"),
        hub_url=reverse("warehousing:packaging_hub"),
        materials_groups=[
            _link("packagingmaterial", _("Packaging Materials")),
            _link("packagingsupplier", _("Packaging Suppliers")),
        ],
        transactions_groups=[
            _link("packagingreceiving", _("Receiving Records")),
            _link("packagingstockledger", _("Stock Ledger")),
        ],
        stock_groups=[
            _link("packagingstockbalance", _("Stock Balances")),
            _link("factorypackagingstock", _("Factory Packaging Stock")),
            _link("packingoperation", _("Packing Operations")),
            _link("packagingreconciliation", _("Reconciliation")),
            _link("supplierevaluation", _("Supplier Evaluation")),
        ],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def packaging_data(request):
    materials = PackagingMaterial.objects.all().order_by("material_name")
    balances = {
        b.material_id: b for b in PackagingStockBalance.objects.select_related("material").all()
    }
    rows = []
    for mat in materials:
        bal = balances.get(mat.pk)
        rows.append({
            "material": mat,
            "qty": bal.quantity if bal else 0,
        })
    context = _admin_context(
        request,
        title=_("Packaging Data"),
        rows=rows,
        hub_url=reverse("warehousing:packaging_hub"),
    )
    return render(request, "warehousing/packaging_data.html", context)


@staff_member_required
def packaging_reports(request):
    context = _admin_context(
        request,
        title=_("Packaging Reports"),
        hub_url=reverse("warehousing:packaging_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def packaging_analysis(request):
    context = _admin_context(
        request,
        title=_("Packaging Analysis"),
        hub_url=reverse("warehousing:packaging_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


# ── Final Products ───────────────────────────────────────────

@staff_member_required
def final_products_hub(request):
    context = _admin_context(
        request,
        title=_("Final Products"),
        settings_url=reverse("warehousing:final_products_settings"),
        data_url=reverse("warehousing:final_products_data"),
        reports_url=reverse("warehousing:final_products_reports"),
        data_analysis_url=reverse("warehousing:final_products_analysis"),
    )
    return render(request, "warehousing/final_products_hub.html", context)


@staff_member_required
def final_products_settings(request):
    def _link(model, title):
        return {"url": reverse(f"admin:finished_products_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title=_("Final Products Settings"),
        hub_url=reverse("warehousing:final_products_hub"),
        materials_groups=[
            _link("product", _("Products")),
        ],
        transactions_groups=[
            _link("stockledger", _("Stock Ledger")),
        ],
        stock_groups=[
            _link("stockbalance", _("Stock Balances")),
        ],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def final_products_data(request):
    products = FinishedProduct.objects.all().order_by("product_name")
    balances = FinishedStockBalance.objects.select_related("product", "plant").all()
    product_map = {}
    for b in balances:
        key = b.product_id
        if key not in product_map:
            product_map[key] = {"total": 0, "reserved": 0, "available": 0}
        product_map[key]["total"] += b.total_stock
        product_map[key]["reserved"] += b.reserved
        product_map[key]["available"] += b.available
    rows = []
    for p in products:
        agg = product_map.get(p.pk, {"total": 0, "reserved": 0, "available": 0})
        rows.append({"product": p, **agg})
    context = _admin_context(
        request,
        title=_("Final Products Data"),
        rows=rows,
        hub_url=reverse("warehousing:final_products_hub"),
    )
    return render(request, "warehousing/final_products_data.html", context)


@staff_member_required
def final_products_reports(request):
    context = _admin_context(
        request,
        title=_("Final Products Reports"),
        hub_url=reverse("warehousing:final_products_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def final_products_analysis(request):
    context = _admin_context(
        request,
        title=_("Final Products Analysis"),
        hub_url=reverse("warehousing:final_products_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)
