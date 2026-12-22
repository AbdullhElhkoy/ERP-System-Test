from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_user_theme"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("admin", "أدمن"),
                    ("specialist", "أخصائي"),
                    ("supervisor", "مشرف"),
                    ("chemist", "كميائي"),
                    ("shift_head", "رئيس وردية"),
                    ("department_head", "رئيس قسم"),
                    ("manager", "مدير"),
                ],
                default="specialist",
                max_length=20,
                verbose_name="الدور",
            ),
        ),
    ]
