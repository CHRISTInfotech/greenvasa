from io import BytesIO
from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from marketplace.models import (
    AdminActionLog,
    Area,
    BlockedPhone,
    Category,
    City,
    Listing,
    ListingFlagTerm,
    MarketplaceReport,
    MarketplaceSetting,
    ModeratorProfile,
    SellerProfile,
    get_marketplace_settings,
)

User = get_user_model()


class CustomDashboardTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media_temp = TemporaryDirectory()
        cls.media_override = override_settings(MEDIA_ROOT=cls.media_temp.name)
        cls.media_override.enable()
        cls.private_temp = TemporaryDirectory()
        cls.proof_storage = MarketplaceReport._meta.get_field("proof").storage
        cls.original_proof_location = cls.proof_storage._location
        cls.proof_storage._location = cls.private_temp.name
        cls.proof_storage.__dict__.pop("location", None)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        cls.media_override.disable()
        cls.media_temp.cleanup()
        cls.proof_storage._location = cls.original_proof_location
        cls.proof_storage.__dict__.pop("location", None)
        cls.private_temp.cleanup()
        super().tearDownClass()

    def setUp(self):
        self.city_lavasa = City.objects.get_or_create(slug="lavasa", defaults={"name": "Lavasa", "state": "Maharashtra"})[0]
        self.city_pune = City.objects.get_or_create(slug="pune", defaults={"name": "Pune", "state": "Maharashtra"})[0]
        self.category = Category.objects.get_or_create(slug="electronics", defaults={"name": "Electronics"})[0]

        # 1. Superadmin
        self.superadmin = User.objects.create_superuser(
            username="superadmin", email="super@greenvasa.test", password="pass"
        )

        # 2. City Moderator (Lavasa only)
        self.mod_user = User.objects.create_user(
            username="mod_lavasa", email="mod@greenvasa.test", password="pass", is_staff=True
        )
        ModeratorProfile.objects.create(user=self.mod_user, assigned_city=self.city_lavasa)

        # 3. Regular User (Non-staff)
        self.regular_user = User.objects.create_user(
            username="regular_user", email="reg@greenvasa.test", password="pass", is_staff=False
        )

        # 4. Sellers
        self.seller_lavasa = User.objects.create_user(username="+919811100001", password="pw")
        self.profile_lavasa = SellerProfile.objects.create(
            user=self.seller_lavasa, phone="+919811100001", name="Ramesh Lavasa", city=self.city_lavasa, area="Portofino"
        )

        self.seller_pune = User.objects.create_user(username="+919822200002", password="pw")
        self.profile_pune = SellerProfile.objects.create(
            user=self.seller_pune, phone="+919822200002", name="Suresh Pune", city=self.city_pune, area="Kothrud"
        )

        # 5. Listings
        self.listing_lavasa = Listing.objects.create(
            city=self.city_lavasa,
            category=self.category,
            seller=self.profile_lavasa,
            title="iPhone 14 Lavasa",
            description="Good condition",
            price=45000,
            status=Listing.Status.ACTIVE,
            flagged_for_review=True,
            review_flag_terms="crypto",
        )

        self.listing_pune = Listing.objects.create(
            city=self.city_pune,
            category=self.category,
            seller=self.profile_pune,
            title="Samsung S23 Pune",
            description="Used condition",
            price=40000,
            status=Listing.Status.ACTIVE,
            flagged_for_review=True,
            review_flag_terms="bitcoin",
        )

        # 6. Report
        buf = BytesIO()
        Image.new("RGB", (10, 10), color="blue").save(buf, format="JPEG")
        proof_img = SimpleUploadedFile("proof.jpg", buf.getvalue(), content_type="image/jpeg")

        self.report = MarketplaceReport.objects.create(
            reporter=self.regular_user,
            report_type=MarketplaceReport.ReportType.LISTING,
            target_user=self.seller_lavasa,
            listing=self.listing_lavasa,
            reason=MarketplaceReport.Reason.ADVANCE_PAYMENT,
            description="Demanded advance UPI payment",
            proof=proof_img,
            review_status=MarketplaceReport.ReviewStatus.PENDING,
        )

    # --- Access Control Tests ---
    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("dashboard_index"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_regular_user_denied_access(self):
        self.client.force_login(self.regular_user)
        response = self.client.get(reverse("dashboard_index"))
        self.assertEqual(response.status_code, 302)

    # --- Overview KPI Dashboard Tests ---
    def test_dashboard_index_kpis_superadmin(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("dashboard_index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Admin Dashboard")
        self.assertContains(response, reverse("admin:index"))
        self.assertContains(response, "Active Listings")
        self.assertContains(response, "Open Reports")
        self.assertEqual(response.context["kpis"]["total_listings"], 2)
        self.assertEqual(response.context["kpis"]["flagged_listings"], 2)
        self.assertEqual(response.context["kpis"]["open_reports"], 1)

    def test_dashboard_index_city_scoped_moderator(self):
        self.client.force_login(self.mod_user)
        response = self.client.get(reverse("dashboard_index"))
        self.assertEqual(response.status_code, 200)
        # Scoped to Lavasa only: 1 listing
        self.assertEqual(response.context["kpis"]["total_listings"], 1)
        self.assertEqual(response.context["assigned_city"], self.city_lavasa)

    def test_admin_redirects_to_staff_dashboard(self):
        response = self.client.get("/admin/")
        self.assertRedirects(response, "/administration/dashboard/", fetch_redirect_response=False)

    def test_dashboard_has_requested_url(self):
        self.assertEqual(reverse("dashboard_index"), "/administration/dashboard/")

    def test_default_django_admin_uses_adminpanel(self):
        self.assertEqual(reverse("admin:index"), "/adminpanel/")

    # --- Moderation Queue Tests ---
    def test_moderation_queue_renders_and_filters(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("dashboard_moderation"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "iPhone 14 Lavasa")
        self.assertContains(response, "Samsung S23 Pune")

    def test_moderation_queue_moderator_city_scoped(self):
        self.client.force_login(self.mod_user)
        response = self.client.get(reverse("dashboard_moderation"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "iPhone 14 Lavasa")
        self.assertNotContains(response, "Samsung S23 Pune")

    def test_moderation_approve_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("dashboard_moderation_action", kwargs={"listing_id": self.listing_lavasa.pk, "action": "approve"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.listing_lavasa.refresh_from_db()
        self.assertFalse(self.listing_lavasa.flagged_for_review)
        self.assertEqual(self.listing_lavasa.status, Listing.Status.ACTIVE)

    def test_moderation_hide_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("dashboard_moderation_action", kwargs={"listing_id": self.listing_lavasa.pk, "action": "hide"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.listing_lavasa.refresh_from_db()
        self.assertEqual(self.listing_lavasa.status, Listing.Status.HIDDEN)

    def test_moderator_cannot_moderate_outside_assigned_city(self):
        self.client.force_login(self.mod_user)
        # Attempt to moderate Pune listing while assigned to Lavasa
        response = self.client.post(
            reverse("dashboard_moderation_action", kwargs={"listing_id": self.listing_pune.pk, "action": "approve"})
        )
        self.assertEqual(response.status_code, 403)

    # --- Reports Queue Tests ---
    def test_reports_queue_renders_and_dismisses(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("dashboard_reports"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Demanded advance UPI payment")

        # Dismiss report
        response = self.client.post(
            reverse("dashboard_report_action", kwargs={"report_id": self.report.pk, "action": "dismiss"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertEqual(self.report.review_status, MarketplaceReport.ReviewStatus.DISMISSED)

    def test_report_block_user_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("dashboard_report_action", kwargs={"report_id": self.report.pk, "action": "block-user"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.profile_lavasa.refresh_from_db()
        self.seller_lavasa.refresh_from_db()
        self.assertTrue(self.profile_lavasa.blocked)
        self.assertFalse(self.seller_lavasa.is_active)
        self.assertTrue(BlockedPhone.objects.filter(phone=self.profile_lavasa.phone).exists())

    # --- User Management Tests ---
    def test_users_dashboard_search_and_actions(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("dashboard_users"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ramesh Lavasa")

        # Warn user
        response = self.client.post(
            reverse("dashboard_user_action", kwargs={"profile_id": self.profile_lavasa.pk, "action": "warn"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.profile_lavasa.refresh_from_db()
        self.assertEqual(self.profile_lavasa.warning_count, 1)

        # Verify resident toggle
        response = self.client.post(
            reverse("dashboard_user_action", kwargs={"profile_id": self.profile_lavasa.pk, "action": "verify-resident"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.profile_lavasa.refresh_from_db()
        self.assertTrue(self.profile_lavasa.verified_resident)

    # --- Catalog & Bulk Add Areas Tests ---
    def test_bulk_add_areas(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("dashboard_catalog_action", kwargs={"entity": "area", "action": "bulk-add"}),
            {"city_id": self.city_lavasa.pk, "areas_text": "Sector 1\nSector 2, Sector 3"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Area.objects.filter(city=self.city_lavasa, name="Sector 1").exists())
        self.assertTrue(Area.objects.filter(city=self.city_lavasa, name="Sector 2").exists())
        self.assertTrue(Area.objects.filter(city=self.city_lavasa, name="Sector 3").exists())

    # --- Banned Words Tests ---
    def test_banned_words_bulk_add_and_toggle(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("dashboard_banned_words_action", kwargs={"action": "bulk-add"}),
            {"words_text": "lottery, lucky draw\nfake"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(ListingFlagTerm.objects.filter(term="lottery").exists())
        self.assertTrue(ListingFlagTerm.objects.filter(term="lucky draw").exists())

    # --- Superadmin Settings Tests ---
    def test_settings_superadmin_only(self):
        # Moderator cannot access settings
        self.client.force_login(self.mod_user)
        response = self.client.get(reverse("dashboard_settings"))
        self.assertEqual(response.status_code, 403)

        # Superadmin can update
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("dashboard_settings"),
            {
                "new_seller_listing_limit": "5",
                "new_seller_window_days": "10",
                "seller_auto_hide_report_threshold": "4",
                "signup_limited_to_enabled_cities": "on",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        setting = get_marketplace_settings()
        self.assertEqual(setting.new_seller_listing_limit, 5)
        self.assertEqual(setting.new_seller_window_days, 10)
        self.assertEqual(setting.seller_auto_hide_report_threshold, 4)

    # --- Audit Logs Tests ---
    def test_audit_logs_view(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("dashboard_audit_logs"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Admin Action Audit Logs")
