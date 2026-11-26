from django.db import migrations, models
import marketplace.models


class Migration(migrations.Migration):
    dependencies = [("marketplace", "0002_seed_catalog")]

    operations = [
        migrations.AddField(
            model_name="listing",
            name="area",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="name",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="area",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="sellerprofile",
            name="blocked",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name="phoneotp",
            name="phone",
            field=models.CharField(max_length=16),
        ),
        migrations.AlterField(
            model_name="listingimage",
            name="image",
            field=models.ImageField(upload_to=marketplace.models.listing_image_path),
        ),
    ]
