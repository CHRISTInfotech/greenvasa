import json
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Category, City, Listing, SellerProfile


class SeedDemoCommandTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_override = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_override.enable()
        self.addCleanup(media_override.disable)

        image_dir = Path(self.media_dir.name) / "demo" / "mobiles-tablets"
        image_dir.mkdir(parents=True)
        Image.new("RGB", (4, 4), color="green").save(image_dir / "smartphone.jpg")
        garden_image_dir = Path(self.media_dir.name) / "demo" / "home-decor-garden"
        garden_image_dir.mkdir(parents=True)
        Image.new("RGB", (4, 4), color="green").save(garden_image_dir / "planters.jpg")
        image_map = {
            "images": [
                {
                    "category": "mobiles-tablets",
                    "keywords": ["smartphone"],
                    "default": True,
                    "file": "demo/mobiles-tablets/smartphone.jpg",
                },
                {
                    "category": "vehicles",
                    "keywords": [],
                    "default": True,
                    "file": "demo/mobiles-tablets/smartphone.jpg",
                },
                {
                    "category": "free",
                    "keywords": ["clean ceramic"],
                    "file": "demo/home-decor-garden/planters.jpg",
                }
            ]
        }
        (Path(self.media_dir.name) / "demo" / "demo_images.json").write_text(
            json.dumps(image_map),
            encoding="utf-8",
        )

    def test_seeds_every_category_idempotently_and_attaches_matching_photo(self):
        call_command("seed_demo", force=True, verbosity=0)

        categories = Category.objects.filter(is_active=True, parent__isnull=True)
        self.assertEqual(categories.count(), 18)
        for category in categories:
            listings = Listing.objects.filter(
                category=category,
                is_demo=True,
                status=Listing.Status.ACTIVE,
            )
            self.assertGreaterEqual(listings.count(), 2, category.slug)
            self.assertLessEqual(listings.count(), 3, category.slug)

        smartphone = Listing.objects.get(title="Android smartphone, 128 GB")
        self.assertTrue(smartphone.is_demo)
        self.assertTrue(smartphone.images.exists())
        free_item = Listing.objects.get(title="Free: ceramic planters, set of three")
        self.assertTrue(free_item.images.exists())
        self.assertTrue(
            Listing.objects.get(title="Wi-Fi tablet, 10 inch").images.exists(),
            "A category default image should cover products without a title-specific match.",
        )
        self.assertFalse(
            Listing.objects.filter(
                seller__user__username="demo-seller@greenvasa.local",
                category__slug="vehicles",
                is_demo=True,
                images__isnull=True,
            ).exists(),
            "The seed command should process existing demo listings, not only newly seeded products.",
        )
        pet_listing = Listing.objects.get(title="Pet carrier, medium size")
        self.assertContains(
            self.client.get(pet_listing.get_absolute_url()),
            "images/listing-placeholders/pets.svg",
        )

        first_run_count = Listing.objects.count()
        call_command("seed_demo", force=True, verbosity=0)
        self.assertEqual(Listing.objects.count(), first_run_count)

    def test_category_directory_and_parent_filter_include_subcategories(self):
        city = City.objects.get(slug="lavasa")
        home_response = self.client.get(reverse("city_home", kwargs={"city_slug": city.slug}))
        self.assertTrue(home_response.context["has_more_categories"])
        self.assertEqual(
            [category.slug for category in home_response.context["categories"]],
            [
                "vehicles",
                "mobiles-tablets",
                "electronics",
                "appliances",
                "furniture",
                "kitchen-dining",
                "home-decor-garden",
                "books-education",
            ],
        )
        self.assertContains(home_response, "See all categories")

        response = self.client.get(reverse("categories"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "All categories")
        self.assertContains(response, "Motorcycles")

        user = get_user_model().objects.create_user(username="category-test")
        seller = SellerProfile.objects.create(user=user, city=city, name="Category Test")
        parent = Category.objects.get(slug="vehicles")
        child = Category.objects.get(slug="motorcycles")
        direct_listing = Listing.objects.create(
            city=city,
            category=parent,
            seller=seller,
            title="Category parent test item",
            description="Parent category test listing.",
            price=100,
        )
        child_listing = Listing.objects.create(
            city=city,
            category=child,
            seller=seller,
            title="Category child test item",
            description="Subcategory test listing.",
            price=200,
        )

        parent_response = self.client.get(
            reverse("category_listings", kwargs={"city_slug": city.slug, "category_slug": parent.slug})
        )
        self.assertContains(parent_response, direct_listing.title)
        self.assertContains(parent_response, child_listing.title)
        child_response = self.client.get(
            reverse("category_listings", kwargs={"city_slug": city.slug, "category_slug": child.slug})
        )
        self.assertContains(child_response, child_listing.title)
        self.assertNotContains(child_response, direct_listing.title)
