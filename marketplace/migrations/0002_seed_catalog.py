from django.db import migrations


def seed_catalog(apps, schema_editor):
    City = apps.get_model("marketplace", "City")
    Category = apps.get_model("marketplace", "Category")
    City.objects.get_or_create(slug="lavasa", defaults={"name": "Lavasa", "state": "Maharashtra"})
    categories = [
        ("Vehicles", "vehicles", "🚲"),
        ("Electronics", "electronics", "📱"),
        ("Appliances", "appliances", "🧺"),
        ("Furniture", "furniture", "🪑"),
        ("Home & garden", "home-garden", "🪴"),
        ("Sports & hobbies", "sports-hobbies", "🏏"),
        ("Other", "other", "📦"),
    ]
    for name, slug, icon in categories:
        Category.objects.get_or_create(slug=slug, defaults={"name": name, "icon": icon})


class Migration(migrations.Migration):
    dependencies = [("marketplace", "0001_initial")]
    operations = [migrations.RunPython(seed_catalog, migrations.RunPython.noop)]
