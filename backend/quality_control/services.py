from decimal import Decimal
from custom_permissions.services import can_edit_column
from lab.models import Sample

from .models import QualityDecision


class SeparationOfDuties(PermissionError):
    """القاعدة الذهبية: اللي دخل نتيجة التحليل مش بيعتمد قرارها لوحده."""


def entered_results_by(sample):
    """آخر مستخدم دخل نتيجة على العينة دي، أو None."""
    from lab.models import SampleTestResult

    last = (
        SampleTestResult.objects.filter(sample=sample)
        .exclude(entered_by__isnull=True)
        .order_by("-entered_at", "-pk")
        .first()
    )
    return last.entered_by if last else None


def results_entered_by_user(samples, user):
    """أول عينة من العينات دي دخل نتايجها نفس المستخدم — أو None."""
    for sample in samples:
        if entered_results_by(sample) == user:
            return sample
    return None


def compute_suggested_decision(sample):
    """
    Compare each SampleTestResult against matching ConformityRules.
    Returns (decision, rule) or (None, None) if no rule matches.
    """
    from factory.models import ConformityRule
    from lab.models import SampleTestResult

    rules = ConformityRule.objects.filter(
        source_type=sample.source_type,
        test__isnull=False,
    ).select_related("test", "quality_grade")

    for rule in rules:
        result = SampleTestResult.objects.filter(
            sample=sample, test_name=rule.test.name
        ).first()
        if not result or result.result is None:
            continue

        value = result.result
        if rule.min_value is not None and value < rule.min_value:
            return (QualityDecision.DECISION_REJECT, rule)
        if rule.max_value is not None and value > rule.max_value:
            return (QualityDecision.DECISION_REJECT, rule)

    return (None, None)


def approve_decision(sample, user, final_decision, reason=""):
    """
    Approve a QC decision for a sample.

    - Checks can_edit_column (fail-closed if no permission).
    - Creates/updates QualityDecision.
    - Updates sample.status = 'decided'.
    """
    if not user.is_superuser:
        if not can_edit_column(user, "lab_sample_sheet", "qc_decision"):
            raise PermissionError("You do not have permission to approve QC decisions.")
        if entered_results_by(sample) == user:
            raise SeparationOfDuties(
                "من دخل نتيجة التحليل ما يعتمدش القرار لوحده — لازم مستخدم تاني يعتمده."
            )

    suggested, rule = compute_suggested_decision(sample)

    decision, _ = QualityDecision.objects.update_or_create(
        sample=sample,
        defaults={
            "suggested_decision": suggested or "",
            "suggested_by_rule": rule,
            "final_decision": final_decision,
            "decided_by": user,
            "reason": reason,
        },
    )

    sample.status = Sample.STATUS_DECIDED
    sample.save(update_fields=["status"])

    # نتيجة خارج الحدود أو قرار بالرفض/الحجز → تنبيه فوري
    if final_decision in (QualityDecision.DECISION_REJECT, QualityDecision.DECISION_HOLD) or suggested == QualityDecision.DECISION_REJECT:
        from core.notify import notify_stage_work

        # تنبيه فوري لمراقبة الجودة، وللإدارة اللي يملك السجل (المعمل) في نفس الوقت
        notify_stage_work(
            "qc_decision",
            f"نتيجة خارج الحدود على العينة {sample.sample_code} — القرار: {decision.get_final_decision_display()}",
            body=(reason or "راجع نتائج التحليل والحدود القياسية.")[:200],
            obj=sample,
            level="warning",
            kind="out_of_limit",
            also_stage="lab_sample",
        )

    return decision
