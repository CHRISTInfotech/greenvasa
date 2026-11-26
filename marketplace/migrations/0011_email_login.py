from django.db import migrations, models


def clear_phone_otps(apps, schema_editor):
    apps.get_model("marketplace", "PhoneOTP").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("marketplace", "0010_alter_listingflagterm_options_and_more"),
    ]

    operations = [
        migrations.RunPython(clear_phone_otps, migrations.RunPython.noop),
        migrations.RemoveIndex(model_name="phoneotp", name="marketplace_phone__9c5484_idx"),
        migrations.RenameModel(old_name="PhoneOTP", new_name="EmailOTP"),
        migrations.RenameField(model_name="emailotp", old_name="phone", new_name="email"),
        migrations.AlterField(model_name="emailotp", name="email", field=models.EmailField(max_length=254)),
        migrations.AddIndex(
            model_name="emailotp",
            index=models.Index(fields=["email", "-created_at"], name="gv_emailotp_idx"),
        ),
        migrations.AlterField(
            model_name="sellerprofile",
            name="phone",
            field=models.CharField(blank=True, max_length=16, null=True, unique=True),
        ),
        migrations.CreateModel(
            name="BlockedEmail",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254, unique=True)),
                ("reason", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
