from django.db import migrations


def publish_hidden_demo_listings(apps, schema_editor):
    SellerProfile = apps.get_model("marketplace", "SellerProfile")
    Listing = apps.get_model("marketplace", "Listing")
    demo_seller_ids = SellerProfile.objects.filter(
        user__username="demo-seller@greenvasa.local"
    ).values_list("pk", flat=True)
    Listing.objects.filter(
        seller_id__in=demo_seller_ids,
        status="hidden",
    ).update(status="active")


class Migration(migrations.Migration):

    dependencies = [
        ("marketplace", "0018_listing_expires_at_sellerprofile_login_destination_and_more"),
    ]

    operations = [
        migrations.RunPython(publish_hidden_demo_listings, migrations.RunPython.noop),
    ]
