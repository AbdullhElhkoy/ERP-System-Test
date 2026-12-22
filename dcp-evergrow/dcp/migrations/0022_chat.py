from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("dcp", "0021_sales_notifications"),
    ]

    operations = [
        migrations.CreateModel(
            name="ChatRoom",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("general", "عام"), ("shift", "وردية"), ("dm", "شخصي")], max_length=10, verbose_name="النوع")),
                ("shift_group", models.CharField(blank=True, max_length=1, verbose_name="الوردية")),
                ("dm_key", models.CharField(blank=True, db_index=True, max_length=20, verbose_name="مفتاح الشخصي")),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
            ],
            options={
                "verbose_name": "غرفة شات",
                "verbose_name_plural": "غرف الشات",
                "ordering": ["kind", "shift_group"],
            },
        ),
        migrations.CreateModel(
            name="ChatMessage",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("text", models.TextField(verbose_name="الرسالة")),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, verbose_name="الوقت")),
                ("author", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="dcp_chat_messages", to=settings.AUTH_USER_MODEL, verbose_name="الكاتب")),
                ("room", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="dcp.chatroom")),
            ],
            options={
                "verbose_name": "رسالة",
                "verbose_name_plural": "الرسايل",
                "ordering": ["created_at"],
            },
        ),
        migrations.CreateModel(
            name="ChatRead",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("last_read_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("room", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reads", to="dcp.chatroom")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="dcp_chat_reads", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "قراءة شات",
                "verbose_name_plural": "قراءات الشات",
                "unique_together": {("room", "user")},
            },
        ),
    ]
