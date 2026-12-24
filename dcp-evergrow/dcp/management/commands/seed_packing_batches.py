"""تعبئة لستة باتشات الشكائر من أكواد الباتش المستخدمة على الأطنان.

بيتاخد كل كود باتش مكتوب على طن (SackGroup.packing_batch) وبيتضاف للستة
لو مش موجود. الافتراضي إنه بيوريك اللي هيتعمل من غير ما يكتب حاجة؛
للتشغيل الفعلي:  manage.py seed_packing_batches --apply
"""
from django.core.management.base import BaseCommand

from dcp.models import PackingBatch, SackGroup


class Command(BaseCommand):
    help = "يزرع أكواد الباتش المستخدمة على الأطنان في لستة باتشات الشكاير."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="اكتب فعلاً (بدون كده بيوري بس)")
        parser.add_argument("--kind", choices=["local", "export"],
                            help="نوع الباتشات اللي هتتضاف: local (محلي) أو export (تصدير). مطلوب مع --apply.")

    def handle(self, *args, **options):
        codes = sorted({
            g.packing_batch.strip()
            for g in SackGroup.objects.exclude(packing_batch="").only("packing_batch")
            if g.packing_batch and g.packing_batch.strip()
        })
        have = {b.code for b in PackingBatch.objects.all()}
        missing = [c for c in codes if c not in have]
        self.stdout.write(f"أكواد مستخدمة على أطنان: {len(codes)}")
        for c in codes:
            count = SackGroup.objects.filter(packing_batch=c).count()
            mark = "موجود" if c in have else "هيتضاف"
            self.stdout.write(f"  - {c}  ({count} طن) — {mark}")
        if not missing:
            self.stdout.write("مفيش حاجة تتضاف.")
            return
        if not options["apply"]:
            self.stdout.write(self.style.WARNING("دي معاينة بس. للتشغيل: --apply --kind local|export"))
            return
        kind = options.get("kind") or ""
        if kind not in ("local", "export"):
            self.stdout.write(self.style.ERROR("محتاج --kind local أو --kind export عشان نعرف الباتشات تتحط في أي قسم."))
            return
        for c in missing:
            # الكود القديم كله بيتحفظ كاسم، والرقم بيتساب فاضي لحد ما يتحدد.
            PackingBatch.objects.get_or_create(name=c, number="", defaults={"kind": kind})
        self.stdout.write(self.style.SUCCESS(f"اتضاف {len(missing)} باتش في {kind}."))
