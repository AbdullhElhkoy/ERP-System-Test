"""The plant's raw-material balance, derived from the ledgers that already exist.

Material at a plant changes in exactly two places:

* the store issues material to the plant -> InventoryTransaction
  (``movement_type="out"`` with ``plant=<plant>``)
* production consumes it                 -> the batch reached the product stage

Nothing here is a stored counter, so no code path can forget to move the
balance: the number on the screen is always the sum of the movements that
exist. If an issue is deleted or a batch is undone, the balance follows.
"""

from decimal import Decimal

from django.db.models import Min, Sum

from warehousing.raw_materials.models import InventoryTransaction


def _zero(value):
    return Decimal("0") if value is None else value


def plant_material_rows(plant):
    """One row per material at this plant, with the numbers behind the balance."""
    from factory.models import ProductionBatch

    if plant is None:
        return []

    issues = (
        InventoryTransaction.objects.filter(
            movement_type=InventoryTransaction.MOVEMENT_OUT, plant=plant
        )
        .values("material_id", "material__material_name")
        .annotate(issued=Sum("quantity_tons"))
        .order_by("material__material_name")
    )

    batches = ProductionBatch.objects.filter(plant=plant)
    received = {
        row["material_id"]: _zero(row["total"])
        for row in batches.values("material_id").annotate(total=Sum("quantity_tons"))
    }
    consumed = {
        row["material_id"]: _zero(row["total"])
        for row in batches.filter(
            status__in=(ProductionBatch.STATUS_PRODUCED, ProductionBatch.STATUS_PACKED)
        )
        .values("material_id")
        .annotate(total=Sum("quantity_tons"))
    }

    rows = {}
    for issue in issues:
        material_id = issue["material_id"]
        issued = _zero(issue["issued"])
        rows[material_id] = {
            "material": issue["material__material_name"],
            "issued": issued,
            "received": received.get(material_id, Decimal("0")),
            "consumed": consumed.get(material_id, Decimal("0")),
            "on_hand": issued - consumed.get(material_id, Decimal("0")),
        }

    # A batch can name a material that was never issued (older data, or a plant
    # that opened a batch by hand). It still belongs in the balance, as a
    # negative difference the plant can see.
    for material in (
        batches.exclude(material_id__in=list(rows))
        .values("material_id", "material__material_name")
        .distinct()
    ):
        material_id = material["material_id"]
        rows[material_id] = {
            "material": material["material__material_name"],
            "issued": Decimal("0"),
            "received": received.get(material_id, Decimal("0")),
            "consumed": consumed.get(material_id, Decimal("0")),
            "on_hand": Decimal("0") - consumed.get(material_id, Decimal("0")),
        }

    for row in rows.values():
        row["awaiting_receipt"] = row["issued"] - row["received"]

    return sorted(rows.values(), key=lambda row: row["material"])


def plant_material_total(plant):
    """Tons of raw material the plant holds now, across materials."""
    return sum((row["on_hand"] for row in plant_material_rows(plant)), Decimal("0"))


def plant_material_movements(plant, limit=12):
    """The movements behind the balance: issues in, production consumption out."""
    from factory.models import OutputReading, ProductionBatch

    if plant is None:
        return []

    movements = []
    for issue in (
        InventoryTransaction.objects.filter(
            movement_type=InventoryTransaction.MOVEMENT_OUT, plant=plant
        )
        .select_related("material", "storage")
        .order_by("-transaction_date")[:limit]
    ):
        movements.append(
            {
                "when": issue.transaction_date,
                "material": issue.material.material_name,
                "kind": "issue",
                "quantity": issue.quantity_tons,
                "reference": issue.storage.storage_name if issue.storage_id else "",
            }
        )

    produced_at = {
        row["batch_id"]: row["first"]
        for row in OutputReading.objects.filter(plant=plant, batch__isnull=False)
        .values("batch_id")
        .annotate(first=Min("sampled_at"))
    }
    consumed_batches = (
        ProductionBatch.objects.filter(
            plant=plant,
            status__in=(ProductionBatch.STATUS_PRODUCED, ProductionBatch.STATUS_PACKED),
            pk__in=list(produced_at),
        )
        .select_related("material")
        .order_by("-received_at")[:limit]
    )
    for batch in consumed_batches:
        movements.append(
            {
                "when": produced_at[batch.pk],
                "material": batch.material.material_name,
                "kind": "consumed",
                "quantity": -batch.quantity_tons,
                "reference": "",
            }
        )

    movements.sort(key=lambda row: row["when"], reverse=True)
    return movements[:limit]


def issued_in_period(date_from, date_to, plant=None, material=None):
    """What the store issued to each plant in a date range, per material.

    Reads the same ledger as ``plant_material_rows``: only an issue carries a
    plant, so ``movement_type="out"`` with a plant is exactly "material the
    store handed to a plant". Returns the rows, the totals per plant and per
    material, the grand total and the movements behind them.
    """
    from django.db.models import Count

    issues = InventoryTransaction.objects.filter(
        movement_type=InventoryTransaction.MOVEMENT_OUT,
        plant__isnull=False,
        transaction_date__date__gte=date_from,
        transaction_date__date__lte=date_to,
    )
    if plant is not None:
        issues = issues.filter(plant=plant)
    if material:
        issues = issues.filter(material__material_name=material)

    grouped = (
        issues.values(
            "plant_id",
            "plant__plant_name",
            "material__material_name",
        )
        .annotate(issued=Sum("quantity_tons"), moves=Count("id"))
        .order_by("plant__plant_name", "material__material_name")
    )

    plants = {}
    material_totals = {}
    grand_total = _zero(None)
    for row in grouped:
        tons = _zero(row["issued"])
        key = row["plant_id"]
        entry = plants.setdefault(
            key,
            {"plant": row["plant__plant_name"], "materials": [], "total": _zero(None), "moves": 0},
        )
        entry["materials"].append(
            {"material": row["material__material_name"], "issued": tons, "moves": row["moves"]}
        )
        entry["total"] += tons
        entry["moves"] += row["moves"]
        material_totals[row["material__material_name"]] = (
            material_totals.get(row["material__material_name"], _zero(None)) + tons
        )
        grand_total += tons

    movements = [
        {
            "when": issue.transaction_date,
            "plant": issue.plant.plant_name,
            "material": issue.material.material_name,
            "storage": issue.storage.storage_name if issue.storage_id else "",
            "quantity": issue.quantity_tons,
            "notes": issue.notes,
        }
        for issue in issues.select_related("plant", "material", "storage").order_by(
            "-transaction_date"
        )[:300]
    ]

    return {
        "plants": sorted(plants.values(), key=lambda entry: entry["total"], reverse=True),
        "material_totals": sorted(material_totals.items(), key=lambda pair: pair[1], reverse=True),
        "grand_total": grand_total,
        "movements": movements,
        "count": sum(entry["moves"] for entry in plants.values()),
    }
