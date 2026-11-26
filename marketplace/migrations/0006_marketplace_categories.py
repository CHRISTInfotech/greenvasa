from django.db import migrations


def update_categories(apps, schema_editor):
    Category = apps.get_model("marketplace", "Category")
    Category.objects.filter(slug="other").update(slug="others", name="Others")
    Category.objects.filter(slug__in=["home-garden", "sports-hobbies"]).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [("marketplace", "0005_profile_city_blocked_phones_favorites")]
    operations = [migrations.RunPython(update_categories, migrations.RunPython.noop)]
