import io
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.core.files.storage import storages
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageOps


class City(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=80, unique=True)
    state = models.CharField(max_length=80, default="Maharashtra")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "cities"

    def __str__(self):
        return f"{self.name}, {self.state}"


class Area(models.Model):
    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name="areas")
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["city__name", "name"]
        unique_together = [("city", "name")]

    def __str__(self):
        return f"{self.name}, {self.city.name}"


class SellerProfile(models.Model):
    class LoginDestination(models.TextChoices):
        HOME = "home", "Home page"
        DASHBOARD = "dashboard", "My dashboard"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="seller_profile")
    phone = models.CharField(max_length=16, unique=True, null=True, blank=True)
    name = models.CharField(max_length=80, blank=True)
    area = models.CharField(max_length=100, blank=True)
    login_destination = models.CharField(
        max_length=12,
        choices=LoginDestination.choices,
        default=LoginDestination.HOME,
    )
    city = models.ForeignKey(City, null=True, blank=True, on_delete=models.PROTECT, related_name="residents")
    blocked = models.BooleanField(default=False)
    verified_resident = models.BooleanField(default=False, help_text="Shown as a green tick. Set by an admin after confirming the person lives in the city.")
    safety_hold = models.BooleanField(default=False)
    warning_count = models.PositiveIntegerField(default=0)
    last_warned_at = models.DateTimeField(null=True, blank=True)
    moderation_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def contact_label(self):
        return self.phone or self.user.email or self.user.username

    def __str__(self):
        return self.contact_label


class Category(models.Model):
    name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=60, unique=True)
    icon = models.CharField(max_length=24, default="🛍️")
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="subcategories",
    )

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        if self.parent_id:
            return f"{self.parent.name} / {self.name}"
        return self.name


def listing_expiry_default():
    return timezone.now() + timedelta(days=30)


class BlockedPhone(models.Model):
    phone = models.CharField(max_length=16, unique=True)
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.phone


class BlockedEmail(models.Model):
    email = models.EmailField(unique=True)
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email


class Listing(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SOLD = "sold", "Sold"
        HIDDEN = "hidden", "Hidden"

    class Condition(models.TextChoices):
        NEW = "new", "New"
        LIKE_NEW = "like_new", "Like new"
        USED = "used", "Used"

    class FuelType(models.TextChoices):
        PETROL = "petrol", "Petrol"
        DIESEL = "diesel", "Diesel"
        ELECTRIC = "electric", "Electric"
        CNG = "cng", "CNG"
        OTHER = "other", "Other"

    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="listings")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="listings")
    seller = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name="listings")
    area = models.CharField(max_length=100, blank=True)
    title = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, blank=True)
    description = models.TextField(max_length=3000)
    price = models.PositiveIntegerField(validators=[MinValueValidator(0)])
    price_dropped = models.BooleanField(default=False)
    condition = models.CharField(max_length=12, choices=Condition.choices, default=Condition.USED)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    is_demo = models.BooleanField(default=False, db_index=True)
    flagged_for_review = models.BooleanField(default=False)
    review_flag_terms = models.CharField(max_length=255, blank=True)
    vehicle_brand = models.CharField(max_length=60, blank=True)
    vehicle_model = models.CharField(max_length=60, blank=True)
    vehicle_year = models.PositiveSmallIntegerField(null=True, blank=True)
    vehicle_km_driven = models.PositiveIntegerField(null=True, blank=True)
    vehicle_fuel_type = models.CharField(max_length=20, choices=FuelType.choices, blank=True)
    vehicle_owners = models.PositiveSmallIntegerField(null=True, blank=True)
    item_brand = models.CharField(max_length=60, blank=True)
    item_age = models.CharField(max_length=40, blank=True)
    item_warranty = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(default=listing_expiry_default)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["city", "category", "status", "-created_at"],
                name="gv_city_cat_status_idx",
            ),
            models.Index(
                fields=["city", "status", "-created_at"],
                name="gv_city_status_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        self.slug = (slugify(self.title) or "listing")[:120]
        update_fields = kwargs.get("update_fields")
        if self.pk and (update_fields is None or "price" in update_fields):
            previous_price = type(self).objects.filter(pk=self.pk).values_list("price", flat=True).first()
            if previous_price is not None and previous_price != self.price:
                self.price_dropped = self.price < previous_price
                if update_fields is not None:
                    kwargs["update_fields"] = {*update_fields, "price_dropped"}
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse(
            "listing_detail",
            kwargs={
                "city_slug": self.city.slug,
                "category_slug": self.category.slug,
                "listing_slug": self.slug,
                "listing_id": self.pk,
            },
        )

    def __str__(self):
        return self.title


def listing_image_path(instance, filename):
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"listings/{instance.listing_id}/{uuid.uuid4().hex}.{extension}"


class ListingImage(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=listing_image_path)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if self.image and not self.image._committed:
            with Image.open(self.image) as original:
                image = ImageOps.exif_transpose(original).convert("RGB")
                image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.save(output, format="JPEG", quality=82, optimize=True)
            self.image.save(f"{uuid.uuid4().hex}.jpg", ContentFile(output.getvalue()), save=False)
        super().save(*args, **kwargs)


class ListingDetail(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="details")
    label = models.CharField(max_length=40)
    value = models.CharField(max_length=100)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.label}: {self.value}"


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="favorited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "listing"], name="unique_user_listing_favorite")]
        ordering = ["-created_at"]


class ContactedSeller(models.Model):
    class Method(models.TextChoices):
        PHONE = "phone", "Phone"
        WHATSAPP = "whatsapp", "WhatsApp"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contacted_sellers")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="contact_events")
    method = models.CharField(max_length=8, choices=Method.choices)
    contacted_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "listing"], name="unique_user_contacted_listing"),
        ]
        ordering = ["-contacted_at"]


class AlertSubscription(models.Model):
    """Email me when a new listing matches this city, category and optional keyword."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alerts")
    city = models.ForeignKey(City, on_delete=models.CASCADE, related_name="alerts")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.CASCADE, related_name="alerts")
    keyword = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} - {self.category or 'All'} {self.keyword}".strip()


class ListingFlagTerm(models.Model):
    term = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["term"]
        verbose_name = "banned word"
        verbose_name_plural = "banned words"

    def __str__(self):
        return self.term


def report_proof_path(instance, filename):
    return f"reports/{instance.reporter_id}/{uuid.uuid4().hex}.jpg"


class MarketplaceReport(models.Model):
    class ReportType(models.TextChoices):
        LISTING = "listing", "Listing"
        SELLER = "seller", "Seller"
        BUYER = "buyer", "Buyer"

    class Reason(models.TextChoices):
        FAKE_ITEM = "fake_item", "Fake item"
        ADVANCE_PAYMENT = "advance_payment", "Advance payment demanded"
        ABUSIVE_BEHAVIOUR = "abusive_behaviour", "Abusive behaviour"
        WRONG_CATEGORY = "wrong_category", "Wrong category"
        NON_RESIDENT = "non_resident", "Non-resident"
        OTHER = "other", "Other"

    class ReviewStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        REVIEWED = "reviewed", "Reviewed"
        DISMISSED = "dismissed", "Dismissed"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="marketplace_reports_submitted",
    )
    report_type = models.CharField(max_length=10, choices=ReportType.choices)
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="marketplace_reports_received",
    )
    target_phone = models.CharField(max_length=16, blank=True)
    listing = models.ForeignKey(
        Listing,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports",
    )
    reason = models.CharField(max_length=24, choices=Reason.choices)
    description = models.TextField(max_length=2000)
    proof = models.ImageField(upload_to=report_proof_path, storage=storages["private"], blank=True)
    review_status = models.CharField(
        max_length=10,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["review_status", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "target_user"],
                condition=Q(target_user__isnull=False),
                name="unique_reporter_reported_user",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_phone"],
                condition=~Q(target_phone=""),
                name="unique_reporter_reported_phone",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.proof and not self.proof._committed:
            with Image.open(self.proof) as original:
                image = ImageOps.exif_transpose(original).convert("RGB")
                image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.save(output, format="JPEG", quality=82, optimize=True)
            self.proof.save(f"{uuid.uuid4().hex}.jpg", ContentFile(output.getvalue()), save=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_report_type_display()} report #{self.pk}"


class EmailOTP(models.Model):
    email = models.EmailField()
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["email", "-created_at"], name="gv_emailotp_idx")
        ]

    def __str__(self):
        return f"OTP for {self.email}"


class GoogleIdentity(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="google_identity",
    )
    subject = models.CharField(max_length=255, unique=True)
    email = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Google identity for {self.email}"


class MarketplaceSetting(models.Model):
    new_seller_listing_limit = models.PositiveIntegerField(
        default=3,
        validators=[MinValueValidator(0)],
        help_text="Maximum listings a new seller can post during their initial window.",
    )
    new_seller_window_days = models.PositiveIntegerField(
        default=7,
        validators=[MinValueValidator(1)],
        help_text="Duration in days of the new-seller probationary window.",
    )
    seller_auto_hide_report_threshold = models.PositiveIntegerField(
        default=3,
        validators=[MinValueValidator(1)],
        help_text="Unique reports required to automatically put a seller on safety hold.",
    )
    signup_limited_to_enabled_cities = models.BooleanField(
        default=True,
        help_text="When enabled, users can only select active cities during signup. When disabled, signup is open to all cities.",
    )
    is_customized = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="marketplace_settings_updates",
    )

    class Meta:
        verbose_name = "setting"
        verbose_name_plural = "settings"

    def __str__(self):
        return "Marketplace Configuration Settings"

    def get_new_seller_limit(self):
        if self.is_customized:
            return self.new_seller_listing_limit
        return getattr(settings, "NEW_SELLER_LISTING_LIMIT", self.new_seller_listing_limit)

    def get_new_seller_window_days(self):
        if self.is_customized:
            return self.new_seller_window_days
        return getattr(settings, "NEW_SELLER_LISTING_WINDOW_DAYS", self.new_seller_window_days)

    def get_seller_report_threshold(self):
        if self.is_customized:
            return self.seller_auto_hide_report_threshold
        return getattr(settings, "SELLER_AUTO_HIDE_REPORT_THRESHOLD", self.seller_auto_hide_report_threshold)


def get_marketplace_settings():
    setting = MarketplaceSetting.objects.first()
    if not setting:
        setting = MarketplaceSetting.objects.create(
            new_seller_listing_limit=getattr(settings, "NEW_SELLER_LISTING_LIMIT", 3),
            new_seller_window_days=getattr(settings, "NEW_SELLER_LISTING_WINDOW_DAYS", 7),
            seller_auto_hide_report_threshold=getattr(settings, "SELLER_AUTO_HIDE_REPORT_THRESHOLD", 3),
            signup_limited_to_enabled_cities=True,
            is_customized=False,
        )
    return setting


class ModeratorProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="moderator_profile")
    assigned_city = models.ForeignKey(
        City,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="moderators",
        help_text="Limit this moderator to listings, reports and users in this city. Leave blank to moderate all cities.",
    )
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "moderator profile"
        verbose_name_plural = "moderator profiles"

    def __str__(self):
        city = self.assigned_city.name if self.assigned_city else "All cities"
        return f"{self.user.username} ({city})"


class AdminActionLog(models.Model):
    class Action(models.TextChoices):
        APPROVE_LISTING = "approve_listing", "Approve listing"
        HIDE_LISTING = "hide_listing", "Hide listing"
        DELETE_LISTING = "delete_listing", "Delete listing"
        DISMISS_REPORT = "dismiss_report", "Dismiss report"
        WARN_USER = "warn_user", "Warn user"
        BLOCK_USER = "block_user", "Block user"
        UNBLOCK_USER = "unblock_user", "Unblock user"
        UPDATE_SETTINGS = "update_settings", "Update settings"
        CREATE_RECORD = "create_record", "Create record"
        UPDATE_RECORD = "update_record", "Update record"
        DELETE_RECORD = "delete_record", "Delete record"
        OTHER = "other", "Other"

    admin_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admin_actions",
    )
    action = models.CharField(max_length=40, choices=Action.choices)
    target_model = models.CharField(max_length=50)
    target_id = models.CharField(max_length=64, blank=True)
    target_repr = models.CharField(max_length=255, blank=True)
    details = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "admin action log"
        verbose_name_plural = "admin action logs"

    def __str__(self):
        actor = self.admin_user.username if self.admin_user else "System"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {actor} - {self.get_action_display()} ({self.target_model})"


def log_admin_action(request, action, target_model, target_id="", target_repr="", details=""):
    admin_user = request.user if (request and getattr(request, "user", None) and request.user.is_authenticated) else None
    ip_address = None
    if request:
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            ip_address = x_forwarded_for.split(",")[0].strip()
        else:
            ip_address = request.META.get("REMOTE_ADDR")
    return AdminActionLog.objects.create(
        admin_user=admin_user,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        target_repr=str(target_repr)[:255],
        details=details,
        ip_address=ip_address,
    )


# -------------------------------------------------------------
# Canonical domain model aliases:
# City, Area, User, Listing, ListingImage, Category, Favourite,
# Report, BannedWord, AdminActionLog, Setting
# -------------------------------------------------------------
from django.contrib.auth import get_user_model

User = get_user_model()
Favourite = Favorite
Report = MarketplaceReport
BannedWord = ListingFlagTerm
Setting = MarketplaceSetting
