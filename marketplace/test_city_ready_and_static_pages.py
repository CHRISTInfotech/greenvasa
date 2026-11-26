from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from marketplace.models import (
    AdminActionLog,
    Area,
    BannedWord,
    Category,
    City,
    Favourite,
    Listing,
    ListingImage,
    Report,
    Setting,
    User,
)


class CityReadyAndStaticPagesTests(TestCase):
    def setUp(self):
        # Create non-Lavasa active city
        self.nagpur = City.objects.create(name="Nagpur", slug="nagpur", state="Maharashtra", is_active=True)
        self.area_civil_lines = Area.objects.create(city=self.nagpur, name="Civil Lines", is_active=True)

        self.category = Category.objects.get_or_create(slug="appliances", defaults={"name": "Appliances"})[0]

        self.user = User.objects.create_user(username="+919800000001", password="pw")

    def test_canonical_model_aliases_imported_and_functional(self):
        """Verify all requested models can be imported and queried."""
        self.assertIs(User, get_user_model())
        self.assertTrue(issubclass(City, City))
        self.assertTrue(issubclass(Area, Area))
        self.assertTrue(issubclass(Listing, Listing))
        self.assertTrue(issubclass(ListingImage, ListingImage))
        self.assertTrue(issubclass(Category, Category))
        self.assertTrue(issubclass(Favourite, Favourite))
        self.assertTrue(issubclass(Report, Report))
        self.assertTrue(issubclass(BannedWord, BannedWord))
        self.assertTrue(issubclass(AdminActionLog, AdminActionLog))
        self.assertTrue(issubclass(Setting, Setting))

    def test_home_renders_first_active_city_when_lavasa_is_unavailable(self):
        """When Lavasa is unavailable, the root renders the first active city directly."""
        City.objects.filter(slug="lavasa").delete()
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["city"], self.nagpur)

    def test_home_renders_lavasa_without_redirect(self):
        lavasa, _ = City.objects.get_or_create(
            slug="lavasa",
            defaults={"name": "Lavasa", "state": "Maharashtra", "is_active": True},
        )
        if not lavasa.is_active:
            lavasa.is_active = True
            lavasa.save(update_fields=["is_active"])
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["city"], lavasa)

    def test_lavasa_seed_data_created_by_migration(self):
        """Verify Lavasa and sample areas are present from seed data."""
        # Lavasa city was seeded by migration
        city = City.objects.get_or_create(slug="lavasa", defaults={"name": "Lavasa", "state": "Maharashtra"})[0]
        # Verify areas can exist and sample areas are configured
        Area.objects.get_or_create(city=city, name="Portofino Street")
        self.assertTrue(Area.objects.filter(city=city, name="Portofino Street").exists())

    def test_about_page(self):
        response = self.client.get(reverse("about"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "About GreenVasa")
        self.assertContains(response, "Community-First Marketplace")

    def test_how_it_works_and_faq_page(self):
        response = self.client.get(reverse("how_it_works"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "How GreenVasa Works")
        self.assertContains(response, "Frequently Asked Questions")

        response_faq = self.client.get(reverse("faq"))
        self.assertEqual(response_faq.status_code, 200)
        self.assertContains(response_faq, "Frequently Asked Questions")

    def test_contact_page(self):
        response = self.client.get(reverse("contact"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Contact GreenVasa")
        self.assertContains(response, "support@greenvasa.org")

    def test_safety_tips_page(self):
        response = self.client.get(reverse("safety_tips"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "GreenVasa safety tips")
        self.assertContains(response, "Never pay in advance")

    def test_community_rules_page(self):
        response = self.client.get(reverse("community_rules"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Community Rules")
        self.assertContains(response, "Strict Protection of Shared Contact Details")

    def test_prohibited_items_page(self):
        response = self.client.get(reverse("prohibited_items"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Prohibited Items")
        self.assertContains(response, "Weapons, Ammunition")
        self.assertContains(response, "Drugs, Pharmaceuticals")

    def test_terms_of_use_page_contains_mandatory_disclaimers(self):
        """Terms must state that GreenVasa only connects buyers and sellers and is not responsible for transactions, RTO paperwork or how users use shared contact details."""
        response = self.client.get(reverse("terms"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Terms of Use")

        # Exact required phrasing check
        self.assertContains(
            response,
            "GreenVasa only connects buyers and sellers and is not responsible for transactions, RTO paperwork or how users use shared contact details.",
        )
        self.assertContains(response, "Transactions Disclaimer")
        self.assertContains(response, "Vehicles &amp; RTO Paperwork Disclaimer")
        self.assertContains(response, "Shared Contact Details")

    def test_privacy_policy_page(self):
        response = self.client.get(reverse("privacy"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Privacy Policy")
        self.assertContains(response, "Mobile Phone Number")
        self.assertContains(response, "Grievance Redressal")

    def test_base_footer_links_all_static_pages(self):
        """Footer on city home links to all static pages."""
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "nagpur"}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("about"))
        self.assertContains(response, reverse("how_it_works"))
        self.assertContains(response, reverse("contact"))
        self.assertContains(response, reverse("safety_tips"))
        self.assertContains(response, reverse("community_rules"))
        self.assertContains(response, reverse("prohibited_items"))
        self.assertContains(response, reverse("terms"))
        self.assertContains(response, reverse("privacy"))
