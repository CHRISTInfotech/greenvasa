from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import ListingForm
from .models import (
    Area,
    BlockedEmail,
    BlockedPhone,
    Category,
    City,
    ContactedSeller,
    EmailOTP,
    Favorite,
    Listing,
    ListingDetail,
    ListingFlagTerm,
    MarketplaceReport,
    ModeratorProfile,
    SellerProfile,
)


class MarketplaceTests(TestCase):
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

    @classmethod
    def setUpTestData(cls):
        cache.clear()
        cls.city = City.objects.get(slug="lavasa")
        cls.category = Category.objects.get(slug="vehicles")
        user = get_user_model().objects.create_user(username="+919876543210")
        cls.seller = SellerProfile.objects.create(
            user=user,
            phone=user.username,
            name="Test Neighbour",
            city=cls.city,
        )
        cls.listing = Listing.objects.create(
            city=cls.city,
            category=cls.category,
            seller=cls.seller,
            title="Honda Activa 2019",
            description="Well maintained scooter.",
            price=42000,
            condition="good",
            area="South Lake",
        )

    def test_listing_url_has_city_category_slug_and_id(self):
        self.assertEqual(self.listing.get_absolute_url(), "/lavasa/vehicles/honda-activa-2019-1/")

    def test_edit_page_opens_for_owner_and_seo_files_exist(self):
        self.client.force_login(self.seller.user)
        response = self.client.get(
            reverse("edit_listing", kwargs={"city_slug": "lavasa", "listing_id": self.listing.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/robots.txt").status_code, 200)
        self.assertContains(self.client.get("/sitemap.xml"), "honda-activa-2019-1")

    def test_user_dashboard_requires_login_and_shows_account_sections(self):
        home_response = self.client.get(reverse("home"))
        self.assertNotContains(home_response, "Post your first item")
        self.assertContains(home_response, 'aria-label="Post an item"')
        self.assertContains(home_response, '<span>Post an item</span>')
        response = self.client.get(reverse("user_dashboard"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('user_dashboard')}",
            fetch_redirect_response=False,
        )
        self.client.force_login(self.seller.user)
        self.listing.expires_at = timezone.now() + timedelta(days=5)
        self.listing.save(update_fields=["expires_at"])
        response = self.client.get(reverse("user_dashboard"))
        self.assertContains(response, "My dashboard")
        self.assertContains(response, "My listings")
        self.assertContains(response, "Saved items")
        self.assertContains(response, "Contacted sellers")
        self.assertContains(response, "My reports")
        self.assertContains(response, "Visit site")
        self.assertContains(response, "Expiring soon")

    def test_dashboard_activity_and_contact_actions_are_persisted(self):
        buyer = get_user_model().objects.create_user(
            username="buyer@greenvasa.test",
            email="buyer@greenvasa.test",
            password="Right-Pass-123",
        )
        buyer_profile = SellerProfile.objects.create(user=buyer, name="Buyer", city=self.city)
        self.client.force_login(buyer)
        response = self.client.post(
            reverse(
                "contact_listing",
                kwargs={"listing_id": self.listing.pk, "method": ContactedSeller.Method.WHATSAPP},
            )
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("https://wa.me/"))
        self.assertTrue(ContactedSeller.objects.filter(user=buyer, listing=self.listing).exists())
        response = self.client.post(
            reverse(
                "contact_listing",
                kwargs={"listing_id": self.listing.pk, "method": ContactedSeller.Method.PHONE},
            )
        )
        self.assertEqual(response["Location"], "tel:+919876543210")
        response = self.client.get(reverse("home"))
        self.assertContains(response, "My dashboard")
        self.assertContains(response, "1 seller contacted")
        self.assertEqual(buyer_profile.login_destination, "home")

    def test_login_honors_safe_next_then_profile_destination(self):
        user = get_user_model().objects.create_user(
            username="returning@example.com",
            email="returning@example.com",
            password="Right-Pass-123",
        )
        SellerProfile.objects.create(
            user=user,
            name="Returning neighbour",
            phone="+919000000007",
            city=self.city,
            area="South Lake",
        )
        response = self.client.post(
            reverse("login"),
            {"email": user.email, "password": "Right-Pass-123", "next": reverse("favorites")},
        )
        self.assertRedirects(response, reverse("favorites"), fetch_redirect_response=False)

        self.client.logout()
        user.seller_profile.login_destination = SellerProfile.LoginDestination.DASHBOARD
        user.seller_profile.save(update_fields=["login_destination"])
        response = self.client.post(
            reverse("login"),
            {"email": user.email, "password": "Right-Pass-123", "next": "https://example.com/"},
        )
        self.assertRedirects(response, reverse("user_dashboard"), fetch_redirect_response=False)

    def test_profile_form_exposes_home_as_default_login_destination(self):
        self.client.force_login(self.seller.user)
        response = self.client.get(reverse("profile_setup"))
        self.assertContains(response, "After login, open")
        self.assertContains(response, "Home page")
        self.assertContains(response, "My dashboard")
        response = self.client.post(
            reverse("profile_setup"),
            {
                "name": self.seller.name,
                "phone": "+919876543211",
                "city": self.city.pk,
                "area": "South Lake",
                "login_destination": SellerProfile.LoginDestination.DASHBOARD,
            },
        )
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.login_destination, SellerProfile.LoginDestination.DASHBOARD)

    def test_incomplete_profile_login_preserves_safe_next(self):
        cache.clear()
        user = get_user_model().objects.create_user(
            username="unfinished@example.com",
            email="unfinished@example.com",
            password="Right-Pass-123",
        )
        response = self.client.post(
            reverse("login"),
            {"email": user.email, "password": "Right-Pass-123", "next": reverse("favorites")},
        )
        self.assertRedirects(response, reverse("profile_setup"), fetch_redirect_response=False)
        response = self.client.post(
            reverse("profile_setup"),
            {
                "name": "New neighbour",
                "phone": "+919000000007",
                "city": self.city.pk,
                "area": "South Lake",
            },
        )
        self.assertRedirects(response, reverse("favorites"), fetch_redirect_response=False)

    def test_renew_listing_extends_expiration_and_returns_to_dashboard(self):
        self.client.force_login(self.seller.user)
        self.listing.expires_at = timezone.now() + timedelta(days=1)
        self.listing.save(update_fields=["expires_at"])
        response = self.client.post(
            reverse("renew_listing", kwargs={"listing_id": self.listing.pk}),
            {"next": reverse("user_dashboard")},
        )
        self.assertRedirects(response, reverse("user_dashboard"), fetch_redirect_response=False)
        self.listing.refresh_from_db()
        self.assertGreater(self.listing.expires_at, timezone.now() + timedelta(days=29))

    def test_alerts_create_match_and_unsubscribe(self):
        from django.core import mail
        from .alerts import notify_alert_subscribers, unsubscribe_token
        from .models import AlertSubscription

        buyer = get_user_model().objects.create_user(username="buyer@example.com", email="buyer@example.com")
        self.client.force_login(buyer)
        self.assertEqual(self.client.get(reverse("my_alerts")).status_code, 200)
        self.client.post(reverse("my_alerts"), {"category": "vehicles", "keyword": "activa"})
        self.client.post(reverse("my_alerts"), {"category": "vehicles", "keyword": "bullet"})
        self.assertEqual(AlertSubscription.objects.filter(user=buyer).count(), 2)
        notify_alert_subscribers(self.listing, "http://testserver")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/alerts/stop/", mail.outbox[0].body)
        sub = AlertSubscription.objects.get(user=buyer, keyword="activa")
        self.client.logout()
        url = reverse("alert_unsubscribe", args=[unsubscribe_token(sub)])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url)
        self.assertFalse(AlertSubscription.objects.filter(pk=sub.pk).exists())

    def test_verified_resident_badge_and_icons_render(self):
        self.client.force_login(self.seller.user)
        url = self.listing.get_absolute_url()
        self.assertNotContains(self.client.get(url), "Verified Resident")
        self.seller.verified_resident = True
        self.seller.save()
        response = self.client.get(url)
        self.assertContains(response, "Verified Resident")
        self.assertContains(response, "<svg")
        self.assertContains(response, "Call seller")

    def test_city_page_shows_listings(self):
        Area.objects.get_or_create(city=self.city, name=self.listing.area)
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Honda Activa 2019")
        self.assertContains(response, "Buy and sell in Lavasa,")
        self.assertContains(response, "neighbour to neighbour")
        self.assertContains(response, 'class="min-h-[72vh] flex-1 w-full marketplace-home-main has-hero"')
        self.assertContains(response, "Explore categories")
        self.assertContains(response, ">All</span>")
        self.assertContains(response, "Vehicles")
        self.assertContains(response, "See all categories")
        self.assertContains(response, "Fresh in Lavasa")
        self.assertContains(response, "Filter by area")
        self.assertContains(response, 'aria-label="Alerts"')
        self.assertContains(response, 'aria-label="Main navigation"')
        self.assertContains(response, "Saved")
        self.assertContains(response, 'id="listing-loading"')
        self.assertContains(self.client.get(reverse("categories")), "Services")
        self.assertContains(response, 'value="South Lake"')
        filtered_response = self.client.get(
            reverse("city_home", kwargs={"city_slug": "lavasa"}),
            {"area": self.listing.area},
        )
        self.assertContains(filtered_response, "Honda Activa 2019")

    def test_home_category_and_area_filters_have_single_server_selection(self):
        Area.objects.get_or_create(city=self.city, name=self.listing.area)
        city_url = reverse("city_home", kwargs={"city_slug": "lavasa"})
        category_url = reverse(
            "category_listings",
            kwargs={"city_slug": "lavasa", "category_slug": "vehicles"},
        )

        all_response = self.client.get(city_url)
        self.assertEqual(all_response.content.decode().count('class="category-icon-link chip-active"'), 1)
        self.assertNotContains(all_response, "home-post-button")
        self.assertNotContains(all_response, "Shop by society")
        self.assertContains(all_response, ">All Lavasa</option>")
        self.assertContains(all_response, ">All</span>")
        self.assertContains(all_response, 'name="area"')
        area_select = all_response.content.decode().split('<select id="browse-area"', 1)[1].split("</select>", 1)[0]
        self.assertEqual(area_select.count("selected"), 1)

        area_response = self.client.get(city_url, {"area": self.listing.area})
        self.assertContains(
            area_response,
            f'<option value="{self.listing.area}" selected>{self.listing.area}</option>',
        )
        self.assertNotContains(area_response, 'value="" selected')
        area_select = area_response.content.decode().split('<select id="browse-area"', 1)[1].split("</select>", 1)[0]
        self.assertEqual(area_select.count("selected"), 1)

        other_category_url = reverse(
            "category_listings",
            kwargs={"city_slug": "lavasa", "category_slug": "others"},
        )
        category_response = self.client.get(category_url)
        self.assertEqual(category_response.content.decode().count('class="category-icon-link chip-active"'), 1)
        self.assertContains(category_response, 'class="category-icon-link chip-active"')
        other_category_response = self.client.get(other_category_url)
        self.assertEqual(
            other_category_response.content.decode().count('class="category-icon-link chip-active"'),
            1,
        )

    def test_browse_filters_replace_only_the_browse_section_for_htmx(self):
        city_url = reverse("city_home", kwargs={"city_slug": "lavasa"})
        category_url = reverse(
            "category_listings",
            kwargs={"city_slug": "lavasa", "category_slug": "vehicles"},
        )

        for url in (city_url, category_url):
            response = self.client.get(url, HTTP_HX_REQUEST="true")

            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.content.decode().startswith('<section id="browse">'))
            self.assertNotContains(response, "<!doctype html>")
            self.assertContains(response, 'hx-target="#browse"')
            self.assertContains(response, 'hx-select="#browse"')
            self.assertContains(response, 'hx-swap="outerHTML"')
            self.assertContains(response, 'hx-push-url="true"')
            self.assertContains(response, "#browse")
            self.assertContains(response, "listing-results")

    def test_shared_header_marks_only_the_current_navigation_link(self):
        urls = (
            reverse("city_home", kwargs={"city_slug": "lavasa"}),
            reverse(
                "category_listings",
                kwargs={"city_slug": "lavasa", "category_slug": "vehicles"},
            ),
            reverse("how_it_works"),
        )

        for url in urls:
            response = self.client.get(url)
            content = response.content.decode()

            self.assertContains(response, '<header class="gv-navbar')
            self.assertEqual(content.count('class="gv-nav-link gv-nav-link--active"'), 1)

    def test_all_category_filter_shows_every_listing(self):
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}))

        self.assertContains(response, ">All</span>")
        self.assertContains(response, self.listing.title)
        self.assertContains(response, self.listing.get_absolute_url())

    def test_removed_home_eco_counter_stays_hidden(self):
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}))
        self.assertNotContains(response, "items given a second life in Lavasa")
        self.assertContains(response, "Explore categories")

    def test_price_drop_and_verified_badges_render_on_listing_cards(self):
        self.listing.price = 38000
        self.listing.save()
        self.seller.verified_resident = True
        self.seller.save(update_fields=["verified_resident"])

        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}))

        self.assertContains(response, "Price dropped")
        self.assertContains(response, "Verified")
        self.assertTrue(self.listing.price_dropped)

    def test_price_drop_badge_clears_after_price_increase(self):
        self.listing.price = 38000
        self.listing.save()
        self.listing.price = 45000
        self.listing.save(update_fields=["price"])
        self.assertFalse(self.listing.price_dropped)

    def test_home_page_renders_mobile_navigation_icons(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="Main navigation"')
        self.assertContains(response, "<svg")

    def test_listing_cards_show_category_illustration_when_no_photo_is_available(self):
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}))

        self.assertContains(response, "listing-placeholders/vehicles.svg")
        self.assertContains(response, "Vehicle category illustration for Honda Activa 2019")
        self.assertContains(response, "Well maintained scooter.")

    def test_latest_listings_are_paginated(self):
        for index in range(24):
            Listing.objects.create(
                city=self.city,
                category=self.category,
                seller=self.seller,
                title=f"Neighbour scooter {index}",
                description="Ready for a new home.",
                price=10000 + index,
            )
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}))
        self.assertContains(response, "Page 1 of 2")
        response = self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"}), {"page": 2})
        self.assertContains(response, "Honda Activa 2019")

    def test_htmx_search_returns_only_the_results_fragment(self):
        response = self.client.get(
            reverse("city_home", kwargs={"city_slug": "lavasa"}),
            {"q": "Honda"},
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(response, 'id="listing-results"')
        self.assertContains(response, "Honda Activa 2019")
        self.assertNotContains(response, "<html")

    def test_listing_filters_by_price_area_and_condition(self):
        response = self.client.get(
            reverse("city_home", kwargs={"city_slug": "lavasa"}),
            {"min_price": "40000", "max_price": "50000", "area": "South", "condition": "good"},
        )
        self.assertContains(response, "Honda Activa 2019")
        response = self.client.get(
            reverse("city_home", kwargs={"city_slug": "lavasa"}),
            {"max_price": "1000"},
        )
        self.assertNotContains(response, "Honda Activa 2019")

    def test_listing_page_redirects_to_canonical_slug(self):
        response = self.client.get(
            reverse(
                "listing_detail",
                kwargs={
                    "city_slug": "lavasa",
                    "category_slug": "vehicles",
                    "listing_slug": "wrong-title",
                    "listing_id": self.listing.pk,
                },
            )
        )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], self.listing.get_absolute_url())

    def test_signed_in_listing_detail_shows_call_whatsapp_and_share(self):
        self.client.force_login(self.seller.user)
        response = self.client.get(self.listing.get_absolute_url())
        self.assertContains(
            response,
            reverse("contact_listing", kwargs={"listing_id": self.listing.pk, "method": "phone"}),
        )
        self.assertContains(
            response,
            reverse("contact_listing", kwargs={"listing_id": self.listing.pk, "method": "whatsapp"}),
        )
        self.assertContains(response, "Share on WhatsApp")
        self.assertContains(response, "Never pay in advance. Pay only after you inspect the item.")
        self.assertContains(response, "Vehicle RTO transfer checklist")
        self.assertContains(response, "https://parivahan.gov.in/parivahan/")
        self.assertContains(response, "listing-placeholders/vehicles.svg")
        self.assertContains(response, "Category illustration")
        self.assertContains(response, "Well maintained scooter.")

    def test_pet_listing_detail_omits_condition_and_shows_rehoming_fee(self):
        self.listing.category = Category.objects.get(slug="pets")
        self.listing.title = "Friendly cat"
        self.listing.save()

        response = self.client.get(self.listing.get_absolute_url())

        self.assertContains(response, "Adoption / rehoming fee")
        self.assertNotContains(response, "Used")
        self.assertContains(response, "Meet the pet and confirm their care needs")

    def test_service_and_wanted_listing_details_use_category_labels(self):
        self.listing.category = Category.objects.get(slug="services")
        self.listing.price = 0
        self.listing.condition = ""
        self.listing.save()
        service_response = self.client.get(self.listing.get_absolute_url())
        self.assertContains(service_response, "Free service")
        self.assertContains(service_response, "Check the provider’s experience")
        self.assertNotContains(service_response, "Used")

        self.listing.category = Category.objects.get(slug="wanted")
        self.listing.condition = Listing.Condition.NEW
        self.listing.save()
        wanted_response = self.client.get(self.listing.get_absolute_url())
        self.assertContains(wanted_response, "Budget flexible")
        self.assertContains(wanted_response, "Preferred condition: New")
        self.assertNotContains(wanted_response, "Used")

    def test_seller_profile_has_report_action(self):
        user = get_user_model().objects.create_user(username="+919876543218")
        self.client.force_login(user)
        response = self.client.get(reverse("seller_public_profile", kwargs={"seller_id": self.seller.pk}))
        self.assertContains(response, "Report this seller")
        self.assertContains(response, "Test Neighbour")

    def test_safety_tips_explain_no_online_payments(self):
        response = self.client.get(reverse("safety_tips"))
        self.assertContains(response, "does not offer online payments, wallets or escrow")
        self.assertContains(response, "Never pay in advance. Pay only after you inspect the item.")


    def test_selling_requires_login(self):
        response = self.client.get(reverse("create_listing", kwargs={"city_slug": "lavasa"}))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    def test_signup_then_login_with_password(self):
        response = self.client.post(
            reverse("signup"),
            {"email": "New.Neighbour@Example.com", "password1": "Lavasa-Pass-77", "password2": "Lavasa-Pass-77"},
        )
        self.assertRedirects(response, reverse("profile_setup"))
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        response = self.client.post(
            reverse("profile_setup"),
            {"name": "New Neighbour", "phone": "+919876543299", "city": self.city.pk, "area": "South Lake"},
        )
        self.assertEqual(response["Location"], reverse("home"))
        self.client.post(reverse("logout"))
        response = self.client.post(reverse("login"), {"email": "NEW.neighbour@example.com", "password": "Lavasa-Pass-77"})
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_wrong_password_and_weak_password_rejected(self):
        get_user_model().objects.create_user(username="p@example.com", email="p@example.com", password="Right-Pass-123")
        response = self.client.post(reverse("login"), {"email": "p@example.com", "password": "wrong"})
        self.assertContains(response, "Email or password is not correct")
        response = self.client.post(
            reverse("signup"), {"email": "weak@example.com", "password1": "12345678", "password2": "12345678"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="weak@example.com").exists())
        response = self.client.post(
            reverse("signup"), {"email": "p@example.com", "password1": "Another-Pass-9", "password2": "Another-Pass-9"}
        )
        self.assertContains(response, "already exists")

    def test_password_reset_sends_email_even_for_old_accounts(self):
        from django.core import mail

        old = get_user_model().objects.create_user(username="old@example.com", email="old@example.com")
        self.assertFalse(old.has_usable_password())
        self.client.post(reverse("password_reset"), {"email": "old@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/password-reset/", mail.outbox[0].body)

    def test_profile_phone_must_be_unique_and_not_blocked(self):
        user = get_user_model().objects.create_user(username="a@example.com", email="a@example.com")
        SellerProfile.objects.create(user=user)
        self.client.force_login(user)
        payload = {"name": "A", "city": self.city.pk, "area": "South Lake"}
        response = self.client.post(reverse("profile_setup"), {**payload, "phone": self.seller.phone})
        self.assertContains(response, "already linked")
        BlockedPhone.objects.create(phone="+919000000001")
        response = self.client.post(reverse("profile_setup"), {**payload, "phone": "+919000000001"})
        self.assertContains(response, "cannot be used")

    def test_posting_requires_phone_in_profile(self):
        user = get_user_model().objects.create_user(username="b@example.com", email="b@example.com")
        SellerProfile.objects.create(user=user, name="B", city=self.city, area="South Lake")
        self.client.force_login(user)
        response = self.client.get(reverse("create_listing", kwargs={"city_slug": "lavasa"}))
        self.assertRedirects(response, reverse("profile_setup"))

    def test_post_item_form_uses_lavasa_background(self):
        self.client.force_login(self.seller.user)
        response = self.client.get(reverse("create_listing", kwargs={"city_slug": "lavasa"}))
        self.assertEqual(response.status_code, 200)
        category_queryset = response.context["form"].fields["category"].queryset
        self.assertTrue(all(category.parent_id is None for category in category_queryset))
        self.assertEqual(
            set(category_queryset.values_list("pk", flat=True)),
            set(Category.objects.filter(is_active=True, parent__isnull=True).values_list("pk", flat=True)),
        )
        self.assertContains(response, "listing-form-page")
        self.assertContains(response, 'aria-labelledby="listing-photos-title"')
        self.assertContains(response, 'aria-labelledby="listing-details-title"')
        self.assertContains(response, 'aria-labelledby="listing-price-title"')
        self.assertContains(response, 'aria-labelledby="listing-contact-title"')
        self.assertContains(response, "GREENVASA MARKETPLACE")
        self.assertContains(response, 'id="vehicle-fields"')
        self.assertContains(response, f'data-vehicle-category="{self.category.pk}"')
        self.assertContains(response, 'id="condition-field"')
        self.assertContains(response, 'id="listing-category-slugs"')
        self.assertContains(response, '"pets"')
        self.assertContains(response, '"services"')
        self.assertContains(response, '"wanted"')
        self.assertContains(response, "Post item")
        self.assertContains(response, 'class="gv-mobile-nav"')
        self.assertContains(response, "<footer")
        self.assertContains(response, "+919876543210")
        self.assertContains(response, 'href="/static/css/app.css')
        app_css = (Path(__file__).resolve().parents[1] / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("body.listing-form-page", app_css)
        self.assertIn("lavasa-desktop-panorama.webp", app_css)

    def test_pets_do_not_require_condition(self):
        pets = Category.objects.get(slug="pets")
        form = ListingForm(
            data={
                "category": pets.pk,
                "title": "Friendly cat",
                "description": "Looking for a caring home.",
                "price": "0",
                "condition": "",
                "area": "South Lake",
            },
            city=self.city,
        )

        self.assertNotIn("condition", form.errors)
        self.assertEqual(form.cleaned_data["condition"], "")

    def test_regular_items_still_require_condition(self):
        form = ListingForm(
            data={
                "category": Category.objects.get(slug="electronics").pk,
                "title": "Phone",
                "description": "Works well.",
                "price": "1000",
                "condition": "",
                "area": "South Lake",
            },
            city=self.city,
        )

        self.assertIn("condition", form.errors)

    def test_free_listings_do_not_require_a_price_and_are_set_to_zero(self):
        form = ListingForm(
            data={
                "category": Category.objects.get(slug="free").pk,
                "title": "Free chair",
                "description": "Good condition.",
                "price": "",
                "condition": "used",
                "area": "South Lake",
            },
            city=self.city,
        )

        self.assertNotIn("price", form.errors)
        self.assertEqual(form.cleaned_data["price"], 0)

    def test_services_and_wanted_items_do_not_require_condition(self):
        for slug in ("services", "wanted"):
            with self.subTest(category=slug):
                form = ListingForm(
                    data={
                        "category": Category.objects.get(slug=slug).pk,
                        "title": "Neighbourhood listing",
                        "description": "Details available on request.",
                        "price": "0",
                        "condition": "",
                        "area": "South Lake",
                    },
                    city=self.city,
                )

                self.assertNotIn("condition", form.errors)

    def test_edit_form_keeps_existing_subcategory_available(self):
        subcategory = Category.objects.filter(parent=self.category, is_active=True).first()
        self.assertIsNotNone(subcategory)
        self.listing.category = subcategory
        self.listing.save(update_fields=["category"])

        form = ListingForm(instance=self.listing, city=self.city)

        self.assertIn(subcategory, form.fields["category"].queryset)
        self.assertTrue(
            all(
                category.parent_id is None or category.pk == subcategory.pk
                for category in form.fields["category"].queryset
            )
        )

    def _post_with_details(self, labels, values):
        self.client.force_login(self.seller.user)
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        return self.client.post(
            reverse("create_listing", kwargs={"city_slug": "lavasa"}),
            {
                "category": self.category.pk,
                "title": "Custom detail desk",
                "description": "Solid wood.",
                "price": 2500,
                "condition": "used",
                "area": "South Lake",
                "vehicle_brand": "Honda",
                "vehicle_model": "Activa",
                "vehicle_year": 2019,
                "vehicle_km_driven": 12000,
                "vehicle_fuel_type": "petrol",
                "vehicle_owners": 1,
                "detail_label": labels,
                "detail_value": values,
                "images": [SimpleUploadedFile("d.png", image_buffer.getvalue(), content_type="image/png")],
            },
        )

    def test_seller_can_add_custom_details(self):
        response = self._post_with_details(["Screen size", ""], ["43 inch", ""])
        listing = Listing.objects.get(title="Custom detail desk")
        self.assertRedirects(response, listing.get_absolute_url())
        self.assertEqual([(d.label, d.value) for d in listing.details.all()], [("Screen size", "43 inch")])
        self.assertContains(self.client.get(listing.get_absolute_url()), "43 inch")

    def test_custom_details_reject_incomplete_and_payment_text(self):
        response = self._post_with_details(["Size"], [""])
        self.assertContains(response, "needs both a name and a value")
        response = self._post_with_details(["Pay"], ["send to name@okicici"])
        self.assertFalse(Listing.objects.filter(title="Custom detail desk").exists())

    def test_search_matches_category_brand_and_custom_details(self):
        ListingDetail.objects.create(listing=self.listing, label="Colour", value="Teal")
        url = reverse("city_home", kwargs={"city_slug": "lavasa"})
        for term in (self.listing.category.name, self.listing.title.split()[0], "teal"):
            self.assertContains(self.client.get(url, {"q": term}), self.listing.title)
        self.assertNotContains(self.client.get(url, {"q": "zzzznothing"}), self.listing.title)

    def test_listing_creation_is_rate_limited_per_ip(self):
        self.addCleanup(cache.clear)
        cache.set("rl:listing_create:ip:127.0.0.1", 10, timeout=600)
        self.client.force_login(self.seller.user)
        before = Listing.objects.count()
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        response = self.client.post(
            reverse("create_listing", kwargs={"city_slug": "lavasa"}),
            {
                "category": self.category.pk,
                "title": "Blocked desk",
                "description": "Solid wood.",
                "price": 2500,
                "condition": "used",
                "area": "South Lake",
                "vehicle_brand": "Honda",
                "vehicle_model": "Activa",
                "vehicle_year": 2019,
                "vehicle_km_driven": 12000,
                "vehicle_fuel_type": "petrol",
                "vehicle_owners": 1,
                "images": [SimpleUploadedFile("d.png", image_buffer.getvalue(), content_type="image/png")],
            },
        )
        self.assertContains(response, "Too many listings posted")
        self.assertEqual(Listing.objects.count(), before)

    def test_signed_in_user_can_post_a_listing(self):
        self.client.force_login(self.seller.user)
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        response = self.client.post(
            reverse("create_listing", kwargs={"city_slug": "lavasa"}),
            {
                "category": self.category.pk,
                "title": "Wooden study desk",
                "description": "Solid wood, good condition.",
                "price": 0,
                "condition": "used",
                "area": "South Lake",
                "vehicle_brand": "Honda",
                "vehicle_model": "Activa",
                "vehicle_year": 2019,
                "vehicle_km_driven": 12000,
                "vehicle_fuel_type": "petrol",
                "vehicle_owners": 1,
                "images": [
                    SimpleUploadedFile("desk.png", image_buffer.getvalue(), content_type="image/png")
                ],
            },
        )
        listing = Listing.objects.get(title="Wooden study desk")
        self.assertEqual(listing.price, 0)
        self.assertRedirects(response, listing.get_absolute_url())
        self.assertContains(self.client.get(reverse("city_home", kwargs={"city_slug": "lavasa"})), "Free")
        self.assertContains(self.client.get(listing.get_absolute_url()), "Free")

    def test_flagged_listing_stays_active_for_admin_review(self):
        self.client.force_login(self.seller.user)
        ListingFlagTerm.objects.get_or_create(term="token amount")
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        response = self.client.post(
            reverse("create_listing", kwargs={"city_slug": "lavasa"}),
            {
                "category": Category.objects.get(slug="electronics").pk,
                "title": "Used headphones",
                "description": "Good condition, no issues. Token amount not needed.",
                "price": 800,
                "condition": "used",
                "area": "South Lake",
                "images": [SimpleUploadedFile("headphones.png", image_buffer.getvalue(), content_type="image/png")],
            },
        )
        listing = Listing.objects.get(title="Used headphones")
        self.assertRedirects(response, listing.get_absolute_url())
        self.assertEqual(listing.status, Listing.Status.ACTIVE)
        self.assertTrue(listing.flagged_for_review)
        self.assertIn("token amount", listing.review_flag_terms)

    def test_listing_rejects_upi_and_bank_details(self):
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        form = ListingForm(
            data={
                "category": Category.objects.get(slug="electronics").pk,
                "title": "Headphones",
                "description": "Pay me at seller@okaxis",
                "price": 500,
                "condition": "used",
                "area": "South Lake",
            },
            files={"images": SimpleUploadedFile("item.png", image_buffer.getvalue(), content_type="image/png")},
            city=self.city,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("Do not include UPI IDs", str(form.errors))

    @override_settings(NEW_SELLER_LISTING_LIMIT=0, NEW_SELLER_LISTING_WINDOW_DAYS=7)
    def test_new_seller_posting_limit_is_configurable_and_enforced(self):
        self.client.force_login(self.seller.user)
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        response = self.client.post(
            reverse("create_listing", kwargs={"city_slug": "lavasa"}),
            {
                "category": Category.objects.get(slug="electronics").pk,
                "title": "Test radio",
                "description": "Working radio.",
                "price": 500,
                "condition": "used",
                "area": "South Lake",
                "images": [SimpleUploadedFile("radio.png", image_buffer.getvalue(), content_type="image/png")],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New accounts can post up to 0 listings")
        self.assertFalse(Listing.objects.filter(title="Test radio").exists())

    @override_settings(NEW_SELLER_LISTING_LIMIT=3, NEW_SELLER_LISTING_WINDOW_DAYS=7)
    def test_default_new_seller_cap_blocks_fourth_listing_in_first_week(self):
        for index in range(2):
            Listing.objects.create(
                city=self.city,
                category=Category.objects.get(slug="electronics"),
                seller=self.seller,
                title=f"First-week item {index}",
                description="Used item.",
                price=100,
            )
        self.assertEqual(self.seller.listings.count(), 3)
        self.client.force_login(self.seller.user)
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_buffer, format="PNG")
        response = self.client.post(
            reverse("create_listing", kwargs={"city_slug": "lavasa"}),
            {
                "category": Category.objects.get(slug="electronics").pk,
                "title": "Fourth item",
                "description": "Good condition.",
                "price": 100,
                "condition": "used",
                "area": "South Lake",
                "images": [SimpleUploadedFile("fourth.png", image_buffer.getvalue(), content_type="image/png")],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New accounts can post up to 3 listings")
        self.assertFalse(Listing.objects.filter(title="Fourth item").exists())

    def test_three_distinct_reports_put_seller_on_hold_and_hide_active_listings(self):
        other_seller_listing = Listing.objects.create(
            city=self.city,
            category=Category.objects.get(slug="electronics"),
            seller=self.seller,
            title="Another item",
            description="Also for sale.",
            price=500,
        )
        for index in range(3):
            user = get_user_model().objects.create_user(username=f"+91987654322{index}")
            self.client.force_login(user)
            response = self.client.post(
                reverse("report_listing", kwargs={"listing_id": self.listing.pk}),
                {"reason": "fake_item", "description": f"Report from neighbour {index}."},
            )
            self.assertEqual(response.status_code, 302)
        self.seller.refresh_from_db()
        self.listing.refresh_from_db()
        other_seller_listing.refresh_from_db()
        self.assertTrue(self.seller.safety_hold)
        self.assertEqual(self.listing.status, Listing.Status.HIDDEN)
        self.assertEqual(other_seller_listing.status, Listing.Status.HIDDEN)

    def test_same_user_cannot_count_as_multiple_reports(self):
        user = get_user_model().objects.create_user(username="+919876543219")
        self.client.force_login(user)
        for _ in range(2):
            response = self.client.post(
                reverse("report_listing", kwargs={"listing_id": self.listing.pk}),
                {"reason": "fake_item", "description": "This looks suspicious."},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(MarketplaceReport.objects.filter(reporter=user).count(), 1)

    def test_buyer_report_requires_evidence(self):
        self.client.force_login(self.seller.user)
        response = self.client.post(
            reverse("report_buyer"),
            {
                "target_phone": "+919876543299",
                "reason": "abusive_behaviour",
                "description": "Buyer sent threatening messages.",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Evidence is required when reporting a buyer.")
        self.assertFalse(MarketplaceReport.objects.exists())

    def test_buyer_report_evidence_is_private_and_staff_only(self):
        self.client.force_login(self.seller.user)
        image_buffer = BytesIO()
        Image.new("RGB", (4, 4), color="red").save(image_buffer, format="PNG")
        response = self.client.post(
            reverse("report_buyer"),
            {
                "target_phone": "+919876543299",
                "reason": "abusive_behaviour",
                "description": "Buyer sent threatening messages.",
                "proof": SimpleUploadedFile("evidence.png", image_buffer.getvalue(), content_type="image/png"),
            },
        )
        self.assertEqual(response.status_code, 302)
        report = MarketplaceReport.objects.get(reporter=self.seller.user)
        self.assertTrue(report.proof.storage.exists(report.proof.name))
        with self.assertRaises(ValueError):
            report.proof.url
        self.assertEqual(
            self.client.get(reverse("report_evidence", kwargs={"report_id": report.pk})).status_code,
            404,
        )

        staff_user = get_user_model().objects.create_superuser(username="moderator", password="test-password")
        self.client.force_login(staff_user)
        evidence_response = self.client.get(reverse("report_evidence", kwargs={"report_id": report.pk}))
        self.assertEqual(evidence_response.status_code, 200)
        self.assertEqual(evidence_response["Content-Type"], "image/jpeg")
        self.assertIn("attachment", evidence_response["Content-Disposition"])

    def test_seller_can_change_status_and_delete_own_listing(self):
        self.client.force_login(self.seller.user)
        response = self.client.post(
            reverse("update_listing_status", kwargs={"listing_id": self.listing.pk, "status": "sold"})
        )
        self.assertRedirects(response, reverse("my_listings"), fetch_redirect_response=False)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.Status.SOLD)
        response = self.client.post(reverse("delete_listing", kwargs={"listing_id": self.listing.pk}))
        self.assertRedirects(response, reverse("my_listings"), fetch_redirect_response=False)
        self.assertFalse(Listing.objects.filter(pk=self.listing.pk).exists())

    def test_favorite_toggle_and_page(self):
        self.client.force_login(self.seller.user)
        response = self.client.post(
            reverse("toggle_favorite", kwargs={"listing_id": self.listing.pk}),
            HTTP_HX_REQUEST="true",
        )
        self.assertContains(response, "Remove from favourites")
        self.assertTrue(Favorite.objects.filter(user=self.seller.user, listing=self.listing).exists())
        response = self.client.get(reverse("favorites"))
        self.assertContains(response, "Honda Activa 2019")

    def test_blocked_email_cannot_log_in_or_sign_up(self):
        BlockedEmail.objects.create(email="bad@example.com", reason="Policy violation")
        get_user_model().objects.create_user(username="bad@example.com", email="bad@example.com", password="Right-Pass-123")
        response = self.client.post(reverse("login"), {"email": "bad@example.com", "password": "Right-Pass-123"})
        self.assertContains(response, "cannot create or access")
        BlockedEmail.objects.create(email="bad3@example.com", reason="x")
        response = self.client.post(
            reverse("signup"), {"email": "bad3@example.com", "password1": "Right-Pass-123", "password2": "Right-Pass-123"}
        )
        self.assertContains(response, "cannot create or access")

    def test_staff_login_opens_admin_dashboard(self):
        get_user_model().objects.create_user(
            username="boss@example.com", email="boss@example.com", password="Right-Pass-123", is_staff=True, is_superuser=True
        )
        response = self.client.post(reverse("login"), {"email": "boss@example.com", "password": "Right-Pass-123"})
        self.assertRedirects(response, reverse("dashboard_index"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("home"), follow=True), "Dashboard")

    def test_moderator_login_opens_administration_dashboard(self):
        moderator = get_user_model().objects.create_user(
            username="mod@example.com",
            email="mod@example.com",
            password="Right-Pass-123",
            is_staff=True,
        )
        ModeratorProfile.objects.create(user=moderator, assigned_city=self.city)
        response = self.client.post(
            reverse("login"),
            {"email": moderator.email, "password": "Right-Pass-123"},
        )
        self.assertRedirects(response, reverse("dashboard_index"), fetch_redirect_response=False)

    def test_failed_logins_are_rate_limited(self):
        for _ in range(15):
            self.client.post(reverse("login"), {"email": "x@example.com", "password": "nope"})
        response = self.client.post(reverse("login"), {"email": "x@example.com", "password": "nope"})
        self.assertContains(response, "Too many failed attempts")

    def test_service_worker_allows_app_root_scope(self):
        response = self.client.get(reverse("service_worker"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Service-Worker-Allowed"], "/")
        service_worker = b"".join(response.streaming_content)
        self.assertIn(b'const CACHE_NAME = "greenvasa-v', service_worker)
        self.assertIn(b'"/static/css/app.css?v=', service_worker)
        self.assertIn(b"/static/images/lavasa-lakefront.webp", service_worker)
        self.assertIn(b"/static/images/lavasa-desktop-panorama.webp", service_worker)
        self.assertIn(b"/static/images/lavasa-login-lakeside.webp", service_worker)
