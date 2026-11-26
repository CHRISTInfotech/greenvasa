from io import BytesIO
from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from marketplace.admin_services import (
    assign_moderator_permissions,
    moderation_approve_listing,
    moderation_delete_listing,
    moderation_hide_listing,
    report_block_user,
    report_dismiss,
    report_hide_listing,
    report_unblock_user,
    report_warn_user,
    user_block,
    user_unblock,
    user_warn,
)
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


class AdminBackofficeTests(TestCase):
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

        # Superadmin
        self.superadmin = User.objects.create_superuser(
            username="superadmin", email="admin@greenvasa.test", password="adminpassword123"
        )

        # Moderator for Lavasa
        self.mod_user = User.objects.create_user(
            username="lavasa_mod", email="mod@greenvasa.test", password="modpassword123", is_staff=True
        )
        assign_moderator_permissions(self.mod_user)
        self.mod_profile = ModeratorProfile.objects.create(
            user=self.mod_user, assigned_city=self.city_lavasa, notes="Lavasa local moderator"
        )

        # Standard users and sellers
        self.seller_user = User.objects.create_user(username="+919811111111", password="pw")
        self.seller_profile = SellerProfile.objects.create(
            user=self.seller_user, phone="+919811111111", name="Ramesh", city=self.city_lavasa, area="Portofino"
        )

        self.other_seller_user = User.objects.create_user(username="+919822222222", password="pw")
        self.other_seller_profile = SellerProfile.objects.create(
            user=self.other_seller_user, phone="+919822222222", name="Suresh", city=self.city_pune, area="Kothrud"
        )

        self.reporter = User.objects.create_user(username="+919833333333", password="pw")

        # Listings
        self.listing_lavasa = Listing.objects.create(
            city=self.city_lavasa,
            category=self.category,
            seller=self.seller_profile,
            title="iPhone 13 Mint Condition",
            description="Rare deal, advance deposit required for reservation",
            price=35000,
            status=Listing.Status.ACTIVE,
            flagged_for_review=True,
            review_flag_terms="advance deposit",
        )

        self.listing_pune = Listing.objects.create(
            city=self.city_pune,
            category=self.category,
            seller=self.other_seller_profile,
            title="MacBook Pro M1 Pune",
            description="Great laptop",
            price=60000,
            status=Listing.Status.ACTIVE,
            flagged_for_review=True,
            review_flag_terms="macbook",
        )

        # Proof image
        buf = BytesIO()
        Image.new("RGB", (10, 10), color="red").save(buf, format="JPEG")
        self.proof_image = SimpleUploadedFile("proof.jpg", buf.getvalue(), content_type="image/jpeg")

        # Report
        self.report = MarketplaceReport.objects.create(
            reporter=self.reporter,
            report_type=MarketplaceReport.ReportType.LISTING,
            target_user=self.seller_user,
            listing=self.listing_lavasa,
            reason=MarketplaceReport.Reason.ADVANCE_PAYMENT,
            description="Seller asked for UPI advance payment before meeting.",
            proof=self.proof_image,
            review_status=MarketplaceReport.ReviewStatus.PENDING,
        )

    # -------------------------------------------------------------
    # 1. DEFAULT DJANGO ADMIN TESTS
    # -------------------------------------------------------------
    def test_default_admin_index_renders_for_superadmin(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Django administration")

    def test_default_admin_index_renders_for_city_moderator(self):
        self.client.force_login(self.mod_user)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Django administration")

    # -------------------------------------------------------------
    # 2. MODERATION QUEUE TESTS
    # -------------------------------------------------------------
    def test_moderation_queue_renders_flagged_listings_and_proof(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("admin_moderation_queue"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "iPhone 13 Mint Condition")
        self.assertContains(response, "advance deposit")
        self.assertContains(response, "One-Click Moderation")

    def test_moderation_approve_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_moderation_action", kwargs={"listing_id": self.listing_lavasa.pk, "action": "approve"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.listing_lavasa.refresh_from_db()
        self.assertFalse(self.listing_lavasa.flagged_for_review)
        self.assertEqual(self.listing_lavasa.review_flag_terms, "")
        self.assertEqual(self.listing_lavasa.status, Listing.Status.ACTIVE)

        # Check action log
        log = AdminActionLog.objects.filter(action=AdminActionLog.Action.APPROVE_LISTING, target_id=str(self.listing_lavasa.pk)).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.admin_user, self.superadmin)

    def test_moderation_hide_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_moderation_action", kwargs={"listing_id": self.listing_lavasa.pk, "action": "hide"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.listing_lavasa.refresh_from_db()
        self.assertEqual(self.listing_lavasa.status, Listing.Status.HIDDEN)

        # Check action log
        log = AdminActionLog.objects.filter(action=AdminActionLog.Action.HIDE_LISTING, target_id=str(self.listing_lavasa.pk)).first()
        self.assertIsNotNone(log)

    def test_moderation_delete_action(self):
        listing_id = self.listing_lavasa.pk
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_moderation_action", kwargs={"listing_id": listing_id, "action": "delete"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Listing.objects.filter(pk=listing_id).exists())

        # Check action log
        log = AdminActionLog.objects.filter(action=AdminActionLog.Action.DELETE_LISTING, target_id=str(listing_id)).first()
        self.assertIsNotNone(log)

    def test_moderator_cannot_moderate_outside_assigned_city(self):
        self.client.force_login(self.mod_user)
        # Attempt to moderate Pune listing while assigned to Lavasa
        response = self.client.post(
            reverse("admin_moderation_action", kwargs={"listing_id": self.listing_pune.pk, "action": "approve"})
        )
        self.assertEqual(response.status_code, 403)

    # -------------------------------------------------------------
    # 3. REPORTS QUEUE TESTS
    # -------------------------------------------------------------
    def test_reports_queue_renders_and_filters(self):
        self.client.force_login(self.superadmin)
        response = self.client.get(reverse("admin_reports_queue"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Advance payment demanded")
        self.assertContains(response, "Seller asked for UPI advance payment")
        self.assertContains(response, "Attached Evidence Proof")

    def test_report_dismiss_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_report_action", kwargs={"report_id": self.report.pk, "action": "dismiss"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.report.refresh_from_db()
        self.assertEqual(self.report.review_status, MarketplaceReport.ReviewStatus.DISMISSED)

        log = AdminActionLog.objects.filter(action=AdminActionLog.Action.DISMISS_REPORT, target_id=str(self.report.pk)).first()
        self.assertIsNotNone(log)

    def test_report_warn_user_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_report_action", kwargs={"report_id": self.report.pk, "action": "warn"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.report.refresh_from_db()
        self.assertEqual(self.report.review_status, MarketplaceReport.ReviewStatus.REVIEWED)

        self.seller_profile.refresh_from_db()
        self.assertEqual(self.seller_profile.warning_count, 1)
        self.assertIsNotNone(self.seller_profile.last_warned_at)
        self.assertIn("Warned by superadmin", self.seller_profile.moderation_notes)

        log = AdminActionLog.objects.filter(action=AdminActionLog.Action.WARN_USER).first()
        self.assertIsNotNone(log)

    def test_report_hide_listing_action(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_report_action", kwargs={"report_id": self.report.pk, "action": "hide-listing"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.listing_lavasa.refresh_from_db()
        self.assertEqual(self.listing_lavasa.status, Listing.Status.HIDDEN)

        self.report.refresh_from_db()
        self.assertEqual(self.report.review_status, MarketplaceReport.ReviewStatus.REVIEWED)

    def test_report_block_and_unblock_user_action(self):
        self.client.force_login(self.superadmin)
        # Block user via report
        response = self.client.post(
            reverse("admin_report_action", kwargs={"report_id": self.report.pk, "action": "block-user"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.seller_profile.refresh_from_db()
        self.seller_user.refresh_from_db()
        self.listing_lavasa.refresh_from_db()

        self.assertTrue(self.seller_profile.blocked)
        self.assertFalse(self.seller_user.is_active)
        self.assertEqual(self.listing_lavasa.status, Listing.Status.HIDDEN)
        self.assertTrue(BlockedPhone.objects.filter(phone=self.seller_profile.phone).exists())

        # Unblock user
        response = self.client.post(
            reverse("admin_report_action", kwargs={"report_id": self.report.pk, "action": "unblock-user"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        self.seller_profile.refresh_from_db()
        self.seller_user.refresh_from_db()

        self.assertFalse(self.seller_profile.blocked)
        self.assertFalse(self.seller_profile.safety_hold)
        self.assertTrue(self.seller_user.is_active)
        self.assertFalse(BlockedPhone.objects.filter(phone=self.seller_profile.phone).exists())

    # -------------------------------------------------------------
    # 4. USER MANAGEMENT TESTS
    # -------------------------------------------------------------
    def test_user_management_warn_block_unblock(self):
        self.client.force_login(self.superadmin)

        # Direct warn
        response = self.client.post(
            reverse("admin_user_action", kwargs={"profile_id": self.seller_profile.pk, "action": "warn"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.seller_profile.refresh_from_db()
        self.assertEqual(self.seller_profile.warning_count, 1)

        # Direct block
        response = self.client.post(
            reverse("admin_user_action", kwargs={"profile_id": self.seller_profile.pk, "action": "block"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.seller_profile.refresh_from_db()
        self.assertTrue(self.seller_profile.blocked)
        self.assertTrue(BlockedPhone.objects.filter(phone=self.seller_profile.phone).exists())

        # Direct unblock
        response = self.client.post(
            reverse("admin_user_action", kwargs={"profile_id": self.seller_profile.pk, "action": "unblock"}),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.seller_profile.refresh_from_db()
        self.assertFalse(self.seller_profile.blocked)
        self.assertFalse(BlockedPhone.objects.filter(phone=self.seller_profile.phone).exists())

    # -------------------------------------------------------------
    # 5. CONTENT MANAGEMENT (CATEGORIES, CITIES, AREAS, BANNED WORDS)
    # -------------------------------------------------------------
    def test_bulk_add_areas_without_developer(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_bulk_add_areas"),
            {"city_id": self.city_lavasa.pk, "areas_text": "Portofino Hills\nDasve Boulevard, South Promenade"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Area.objects.filter(city=self.city_lavasa, name="Portofino Hills").exists())
        self.assertTrue(Area.objects.filter(city=self.city_lavasa, name="Dasve Boulevard").exists())
        self.assertTrue(Area.objects.filter(city=self.city_lavasa, name="South Promenade").exists())

        log = AdminActionLog.objects.filter(target_model="Area").first()
        self.assertIsNotNone(log)

    def test_bulk_add_banned_words_without_developer(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("admin_bulk_add_banned_words"),
            {"words_text": "crypto\nwestern union, wire transfer"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(ListingFlagTerm.objects.filter(term="crypto").exists())
        self.assertTrue(ListingFlagTerm.objects.filter(term="western union").exists())
        self.assertTrue(ListingFlagTerm.objects.filter(term="wire transfer").exists())

        log = AdminActionLog.objects.filter(target_model="ListingFlagTerm").first()
        self.assertIsNotNone(log)

    # -------------------------------------------------------------
    # 6. SETTINGS TESTS
    # -------------------------------------------------------------
    def test_marketplace_settings_customization_and_enforcement(self):
        setting = get_marketplace_settings()
        setting.new_seller_listing_limit = 5
        setting.new_seller_window_days = 14
        setting.seller_auto_hide_report_threshold = 2
        setting.signup_limited_to_enabled_cities = False
        setting.is_customized = True
        setting.save()

        self.assertEqual(setting.get_new_seller_limit(), 5)
        self.assertEqual(setting.get_new_seller_window_days(), 14)
        self.assertEqual(setting.get_seller_report_threshold(), 2)
        self.assertFalse(setting.signup_limited_to_enabled_cities)

    # -------------------------------------------------------------
    # 7. ROLES & AUDIT LOGGING TESTS
    # -------------------------------------------------------------
    def test_admin_action_logs_are_recorded(self):
        initial_count = AdminActionLog.objects.count()
        moderation_approve_listing(self.listing_lavasa, self.superadmin)
        self.assertEqual(AdminActionLog.objects.count(), initial_count + 1)

        last_log = AdminActionLog.objects.first()
        self.assertEqual(last_log.action, AdminActionLog.Action.APPROVE_LISTING)
        self.assertEqual(last_log.target_model, "Listing")
        self.assertIn("iPhone 13", last_log.target_repr)
