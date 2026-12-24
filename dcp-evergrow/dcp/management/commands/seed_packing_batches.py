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

    def handle(self, *args, **options):
        codes = sorted({
            g.packing_batch.strip()
            for g in SackGroup.objects.exclude(packing_batch="").only("packing_batch")
            if g.packing_batch and g.packing_batch.strip()
        })
        have = set(PackingBatch.objects.values_list("name", flat=True))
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
            self.stdout.write(self.style.WARNING("دي معاينة بس. للتشغيل: --apply"))
            return
        for c in missing:
            PackingBatch.objects.get_or_create(name=c)
        self.stdout.write(self.style.SUCCESS(f"اتضاف {len(missing)} باتش."))
