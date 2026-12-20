"""سجل المراحل: مفتاح المرحلة ← اسمها وصلاحيتها وشاشتها والرابط المباشر لسجلها.

كل إشعار موجّه لمرحلة بياخد مفتاحها من هنا. مين يستلمه ما بيتكتبش هنا: بيتحدد من
صلاحية المرحلة (الدور) ومن الإدارة المسندة للمرحلة في جدول StageDepartment،
ومن نطاق المصانع بتاع كل مستخدم.
"""

from django.urls import reverse, NoReverseMatch

# مفتاح المرحلة ← اسمها بالعربي والإنجليزي، والصلاحية التي تفتح شاشتها، واسم الرابط.
STAGES = {
    # سلسلة المخزن
    "arrival": {
        "ar": "تسجيل وصول شاحنة", "en": "Record a truck arrival",
        "perm": "raw_materials.add_rawmaterialdelivery",
        "url": "warehousing:delivery_entry", "chain": "warehousing",
    },
    "store_intake": {
        "ar": "الاستلام وكتابة البيانات", "en": "Receive and write the details",
        "perm": "raw_materials.receive_stock",
        "url": "warehousing:store_intake", "chain": "warehousing",
    },
    "lab_sample": {
        "ar": "سحب وتحليل العينة", "en": "Sample and analyse",
        "perm": "raw_materials.add_rawmaterialsample",
        "url": "warehousing:analysis1_entry", "chain": "warehousing",
    },
    "qc_decision": {
        "ar": "قرار مراقبة الجودة", "en": "Quality Control decision",
        "perm": "raw_materials.change_rawmaterialdelivery",
        "url": "warehousing:deliveries_data", "chain": "warehousing",
    },
    "weighing": {
        "ar": "قسيمة الميزان", "en": "Weighbridge ticket",
        "perm": "raw_materials.add_weighbridgeticket",
        "url": "warehousing:weighbridge_data", "chain": "warehousing",
    },
    "store_receipt": {
        "ar": "الاستلام بعد الوزن", "en": "Receipt after weighing",
        "perm": "raw_materials.receive_stock",
        "url": "warehousing:weighing_entry", "chain": "warehousing",
    },
    "plant_issue": {
        "ar": "الصرف للمصنع", "en": "Issue to the plant",
        "perm": "raw_materials.issue_stock",
        "url": "warehousing:issue_entry", "chain": "warehousing",
    },
    # سلسلة المصنع
    "plant_receipt": {
        "ar": "استلام المصنع للخام", "en": "Plant receipt",
        "perm": "factory.plant_receipt",
        "url": "factory:plant_receipt", "chain": "factory",
    },
    "reaction": {
        "ar": "قراءة التفاعل", "en": "Reaction reading",
        "perm": "factory.record_reaction",
        "url": "factory:reaction_entry", "chain": "factory",
    },
    "product": {
        "ar": "تسجيل المنتج النهائي", "en": "Record the finished product",
        "perm": "factory.record_product",
        "url": "factory:product_entry", "chain": "factory",
    },
    "packing": {
        "ar": "التعبئة", "en": "Packing",
        "perm": "factory.record_packing",
        "url": "factory:packing_entry", "chain": "factory",
    },
    "quality_batch": {
        "ar": "باتش الجودة", "en": "Quality batch",
        "perm": "factory.add_qualitybatch",
        "url": "factory:quality_batches", "chain": "factory",
    },
    "allocation": {
        "ar": "تخصيص الباتش للطلبيات", "en": "Allocate the batch to orders",
        "perm": "factory.change_qualitybatch",
        "url": "factory:quality_batches", "chain": "factory",
    },
    "preparation": {
        "ar": "التحضير", "en": "Order preparation",
        "perm": "orders.prepare_shipment",
        "url": "orders:shipment_preparation", "chain": "orders",
    },
    "documents": {
        "ar": "المستندات", "en": "Documents",
        "perm": "orders.load_shipment",
        "url": "orders:shipment_documents", "chain": "orders",
    },
    "loading": {
        "ar": "التحميل", "en": "Loading",
        "perm": "orders.load_shipment",
        "url": "orders:shipment_loading", "chain": "orders",
    },
    "weight_approval": {
        "ar": "اعتماد فرق الوزن", "en": "Weight difference approval",
        "perm": "orders.approve_weight_difference",
        "url": "orders:shipment_loading", "chain": "orders",
    },
    "ncr": {
        "ar": "تقارير عدم المطابقة", "en": "Non-conformance reports",
        "perm": "quality_control.add_nonconformancereport",
        "url": "quality_control:ncr_list", "chain": "quality",
    },
}

# حالة السجل ← المرحلة اللي دورها الآن (نفس منطق سلسلة الشاشات، مكتوب مرة واحدة هنا)
WAREHOUSE_NEXT = {
    "arrived": "store_intake",
    "written": "lab_sample",
    "sampled": "qc_decision",
    "decided": "weighing",
    "weighed": "store_receipt",
}

FACTORY_NEXT = {
    "received": "reaction",
    "reacted": "product",
    "produced": "packing",
}


def stage_label(key, lang="ar"):
    spec = STAGES.get(key) or {}
    return spec.get(lang) or spec.get("ar") or key


def stage_permission(key):
    return (STAGES.get(key) or {}).get("perm", "")


def stage_chain(key):
    return (STAGES.get(key) or {}).get("chain", "")


def next_stage_for(record):
    """المرحلة اللي دورها الآن على السجل ده، أو None لو خلص أو اتقفل."""
    status = getattr(record, "status", "")
    model = type(record).__name__
    if model == "RawMaterialDelivery":
        if status == "decided" and getattr(record, "decision", "") == "rejected":
            return None
        return WAREHOUSE_NEXT.get(status)
    if model == "ProductionBatch":
        return FACTORY_NEXT.get(status)
    return None


def stage_link(key, record=None, plant=None):
    """رابط مباشر لشاشة المرحلة على السجل ده بالذات — مش قائمة عامة."""
    spec = STAGES.get(key) or {}
    name = spec.get("url")
    if not name:
        return ""
    try:
        base = reverse(name)
    except NoReverseMatch:
        return ""
    params = []
    if plant is not None:
        params.append(f"plant={getattr(plant, 'pk', plant)}")
    if record is not None and getattr(record, "pk", None):
        params.append(f"focus={record.pk}")
    return base + ("?" + "&".join(params) if params else "")
