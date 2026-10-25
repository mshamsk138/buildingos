import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("buildings", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="notice",
            name="pinned",
            field=models.BooleanField(default=False, help_text="اعلان سنجاق‌شده همیشه بالای تابلو می‌ماند",
                                      verbose_name="سنجاق‌شده"),
        ),
        migrations.AddField(
            model_name="notice",
            name="updated",
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now, verbose_name="آخرین ویرایش"),
            preserve_default=False,
        ),
        migrations.AlterModelOptions(
            name="notice",
            options={"ordering": ["-pinned", "-created"], "verbose_name": "اعلان", "verbose_name_plural": "تابلو اعلانات"},
        ),
        migrations.AddField(
            model_name="profile",
            name="notices_seen_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="آخرین بازدید تابلو اعلانات"),
        ),
    ]
