from django.contrib import admin

from .models import (
    WeighbridgeTicket,
    Material,
    MaterialForm,
    Supplier,
    MaterialStorage,
    MaterialTest,
    MaterialSpecification,
    RawMaterialDelivery,
    InventoryTransaction,
    RawMaterialLot,
    RawMaterialSample,
    RawMaterialAnalysis,
)


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = (
        "material_code",
        "material_name",
        "is_active",
    )

    search_fields = (
        "material_code",
        "material_name",
    )


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = (
        "supplier_code",
        "supplier_name",
        "phone",
        "is_active",
    )

    search_fields = (
        "supplier_code",
        "supplier_name",
    )


@admin.register(MaterialStorage)
class MaterialStorageAdmin(admin.ModelAdmin):
    list_display = (
        "storage_code",
        "storage_name",
        "material",
        "allow_estimated_issue",
        "is_active",
    )

    list_filter = (
        "material",
        "allow_estimated_issue",
        "is_active",
    )

    search_fields = (
        "storage_code",
        "storage_name",
        "material__material_name",
    )
    
@admin.register(MaterialForm)
class MaterialFormAdmin(admin.ModelAdmin):
    list_display = ("material", "name", "is_active")
    list_filter = ("material", "is_active")
    search_fields = ("name", "material__material_name")


@admin.register(MaterialTest)
class MaterialTestAdmin(admin.ModelAdmin):
    list_display = (
        "material",
        "test_code",
        "test_name",
        "unit",
    )

    list_filter = (
        "material",
    )

    search_fields = (
        "test_code",
        "test_name",
    )


@admin.register(MaterialSpecification)
class MaterialSpecificationAdmin(admin.ModelAdmin):
    list_display = (
        "material",
        "test",
        "specification_min",
        "specification_max",
        "is_active",
    )

    list_filter = (
        "material",
        "is_active",
    )


@admin.register(RawMaterialDelivery)
class RawMaterialDeliveryAdmin(admin.ModelAdmin):
    list_display = (
        "material",
        "supplier",
        "vehicle_number",
        "weight_tons",
        "decision",
        "user",
        "arrived_at",
    )

    list_filter = (
        "material",
        "supplier",
        "decision",
    )

    search_fields = (
        "vehicle_number",
    )

    ordering = (
        "-arrived_at",
    )


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "plant",
        "material",
        "movement_type",
        "quantity_tons",
        "accuracy_type",
        "user",
        "transaction_date",
    )

    list_filter = (
        "material",
        "movement_type",
    )

    ordering = (
        "-transaction_date",
    )


@admin.register(RawMaterialLot)
class RawMaterialLotAdmin(admin.ModelAdmin):
    list_display = (
        "lot_number",
        "delivery",
        "received_quantity",
        "created_at",
    )

    ordering = (
        "-created_at",
    )


@admin.register(RawMaterialSample)
class RawMaterialSampleAdmin(admin.ModelAdmin):
    list_display = (
        "material",
        "sample_stage",
        "delivery",
        "sample_number",
        "sampled_at",
        "sampled_by",
        "user",
    )

    list_filter = (
        "material",
        "sample_stage",
    )

    ordering = (
        "-sampled_at",
    )


@admin.register(RawMaterialAnalysis)
class RawMaterialAnalysisAdmin(admin.ModelAdmin):
    list_display = (
        "sample",
        "test",
        "result",
        "is_conforming",
    )

    list_filter = (
        "test",
        "is_conforming",
    )

    ordering = (
        "test",
    )


@admin.register(WeighbridgeTicket)
class WeighbridgeTicketAdmin(admin.ModelAdmin):
    list_display = ("weighed_at", "direction", "material", "vehicle_number", "loaded_weight", "empty_weight", "net_weight", "weighed_by")
    list_filter = ("direction", "material")
    search_fields = ("vehicle_number", "weighed_by")
    readonly_fields = ("net_weight",)
