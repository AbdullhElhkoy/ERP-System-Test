"""الصلاحية الجديدة بتبدأ مفتوحة للي كانوا بيدخلوا الإخطارات قبل كده: رئيس القسم والمدير والأدمن."""

from django.db import migrations


MANAGING_ROLES = ("admin", "manager", "department_head")


def grant(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(role__in=MANAGING_ROLES).update(can_enter_notices=True)


def revoke(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.update(can_enter_notices=False)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0004_user_can_enter_notices")]
    operations = [migrations.RunPython(grant, revoke)]
