from django.db import migrations, models


def create_services_category(apps, schema_editor):
    Category = apps.get_model("marketplace", "Category")
    Category.objects.get_or_create(
        slug="services",
        defaults={"name": "Services", "icon": "🔧", "is_active": True},
    )


class Migration(migrations.Migration):

    dependencies = [
        ("marketplace", "0016_alter_listing_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="listing",
            name="price_dropped",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(create_services_category, migrations.RunPython.noop),
    ]
