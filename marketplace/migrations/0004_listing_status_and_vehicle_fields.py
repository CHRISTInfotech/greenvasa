from django.db import migrations, models


def migrate_listing_status(apps, schema_editor):
    Listing = apps.get_model("marketplace", "Listing")
    Listing.objects.filter(is_active=True).update(status="active")
    Listing.objects.filter(is_active=False).update(status="hidden")


def rollback_listing_status(apps, schema_editor):
    Listing = apps.get_model("marketplace", "Listing")
    Listing.objects.filter(status="active").update(is_active=True)
    Listing.objects.exclude(status="active").update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [("marketplace", "0003_listing_status_areas_and_vehicle_details")]

    operations = [
        migrations.AddField(
            model_name="listing",
            name="status",
            field=models.CharField(
                choices=[("active", "Active"), ("sold", "Sold"), ("hidden", "Hidden")],
                default="active",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="listing",
            name="vehicle_brand",
            field=models.CharField(blank=True, max_length=60),
        ),
        migrations.AddField(
            model_name="listing",
            name="vehicle_model",
            field=models.CharField(blank=True, max_length=60),
        ),
        migrations.AddField(
            model_name="listing",
            name="vehicle_year",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="listing",
            name="vehicle_km_driven",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="listing",
            name="vehicle_fuel_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("petrol", "Petrol"),
                    ("diesel", "Diesel"),
                    ("electric", "Electric"),
                    ("cng", "CNG"),
                    ("other", "Other"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="listing",
            name="vehicle_owners",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="listing",
            name="condition",
            field=models.CharField(
                choices=[("new", "New"), ("like_new", "Like new"), ("used", "Used")],
                default="used",
                max_length=12,
            ),
        ),
        migrations.RunPython(migrate_listing_status, rollback_listing_status),
        migrations.RemoveIndex(
            model_name="listing",
            name="marketplace_city_id_ee4a10_idx",
        ),
        migrations.RemoveIndex(
            model_name="listing",
            name="marketplace_city_id_1a4167_idx",
        ),
        migrations.RemoveField(model_name="listing", name="is_active"),
        migrations.AddIndex(
            model_name="listing",
            index=models.Index(
                fields=["city", "category", "status", "-created_at"],
                name="gv_city_cat_status_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="listing",
            index=models.Index(
                fields=["city", "status", "-created_at"],
                name="gv_city_status_idx",
            ),
        ),
    ]
