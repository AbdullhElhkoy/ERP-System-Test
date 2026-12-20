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
