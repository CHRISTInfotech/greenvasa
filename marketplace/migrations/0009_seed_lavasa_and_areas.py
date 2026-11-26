from django.db import migrations


def seed_lavasa_and_sample_areas(apps, schema_editor):
    City = apps.get_model("marketplace", "City")
    Area = apps.get_model("marketplace", "Area")

    city, _ = City.objects.get_or_create(
        slug="lavasa",
        defaults={"name": "Lavasa", "state": "Maharashtra", "is_active": True},
    )

    sample_areas = [
        "Portofino Street",
        "Dasve Boulevard",
        "Dasve Circle",
        "Hill View Enclave",
        "South Lake Promenade",
        "Village Walk",
        "Lakeside Enclave",
        "Apollo Circle",
    ]

    for area_name in sample_areas:
        Area.objects.get_or_create(
            city=city,
            name=area_name,
            defaults={"is_active": True},
        )


def remove_lavasa_and_sample_areas(apps, schema_editor):
    City = apps.get_model("marketplace", "City")
    City.objects.filter(slug="lavasa").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("marketplace", "0008_alter_listingflagterm_options_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_lavasa_and_sample_areas, remove_lavasa_and_sample_areas),
    ]

