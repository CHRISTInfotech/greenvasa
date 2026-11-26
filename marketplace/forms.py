import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, UnidentifiedImageError

from .models import (
    BlockedPhone,
    Category,
    City,
    Listing,
    ListingDetail,
    MarketplaceReport,
    SellerProfile,
    get_marketplace_settings,
)


PHONE_INPUT = forms.RegexField(
    regex=r"^\+[1-9]\d{7,14}$",
    max_length=16,
    error_messages={"invalid": "Enter a mobile number in international format, for example +919876543210."},
)


class EmailForm(forms.Form):
    email = forms.EmailField(max_length=254)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class LoginForm(forms.Form):
    email = forms.CharField(max_length=254, label="Email or username")
    password = forms.CharField(strip=False, widget=forms.PasswordInput)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class SignupForm(forms.Form):
    email = forms.EmailField(max_length=254)
    password1 = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirm password", strip=False, widget=forms.PasswordInput)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if get_user_model().objects.filter(username=email).exists():
            raise forms.ValidationError("An account with this email already exists. Please log in.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        elif p1:
            try:
                validate_password(p1)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned


class AnyUserPasswordResetForm(PasswordResetForm):
    """Also lets older accounts that never had a password set one."""

    def get_users(self, email):
        return get_user_model()._default_manager.filter(email__iexact=email, is_active=True)


class ProofImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("help_text", "Optional evidence image (JPG, PNG or WebP, up to 8 MB).")
        super().__init__(*args, **kwargs)

    def to_python(self, data):
        image = super().to_python(data)
        if image and image.size > 8 * 1024 * 1024:
            raise forms.ValidationError("Evidence images must be 8 MB or smaller.")
        if image and image.image.format not in {"JPEG", "PNG", "WEBP"}:
            raise forms.ValidationError("Evidence must be a JPG, PNG or WebP image.")
        return image


class MarketplaceReportForm(forms.ModelForm):
    target_phone = forms.RegexField(
        regex=r"^\+[1-9]\d{7,14}$",
        max_length=16,
        required=False,
        label="Buyer phone number",
        help_text="Use the international format, for example +919876543210.",
    )
    proof = ProofImageField()

    class Meta:
        model = MarketplaceReport
        fields = ["reason", "description", "proof"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, report_type, **kwargs):
        super().__init__(*args, **kwargs)
        self.report_type = report_type
        self.fields["description"].label = "What happened?"
        if report_type == MarketplaceReport.ReportType.BUYER:
            self.fields["target_phone"].required = True
            self.fields["proof"].required = True
            self.fields["proof"].help_text = "Upload a screenshot or other evidence (JPG, PNG or WebP, up to 8 MB)."
        for field in self.fields.values():
            field.widget.attrs["class"] = "field-control"

    def clean_description(self):
        description = self.cleaned_data["description"].strip()
        if not description:
            raise forms.ValidationError("Please describe what happened.")
        return description

    def clean(self):
        cleaned_data = super().clean()
        if self.report_type == MarketplaceReport.ReportType.BUYER and not cleaned_data.get("proof"):
            self.add_error("proof", "Evidence is required when reporting a buyer.")
        return cleaned_data


FINANCIAL_DETAIL_PATTERNS = [
    re.compile(r"\b[\w.+-]{2,}@[a-z][\w.-]{1,}\b", re.IGNORECASE),
    re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.IGNORECASE),
    re.compile(
        r"\b(?:bank\s+)?(?:account|a/c)\s*(?:(?:no|number|details)\.?\s*){0,2}[:#-]?\s*\d{6,18}\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bupi\s*(?:id)?\s*[:=-]\s*[\w.+-]+", re.IGNORECASE),
]


def validate_listing_text(value):
    if any(pattern.search(value) for pattern in FINANCIAL_DETAIL_PATTERNS):
        raise forms.ValidationError(
            "Do not include UPI IDs, email addresses, IFSC codes or bank account details in a listing."
        )
    return value


class ProfileForm(forms.ModelForm):
    phone = forms.RegexField(
        regex=r"^\+[1-9]\d{7,14}$",
        max_length=16,
        label="Mobile number",
        help_text="Shown to logged-in neighbours so they can call or WhatsApp you.",
        error_messages={"invalid": "Enter a mobile number in international format, for example +919876543210."},
    )

    class Meta:
        model = SellerProfile
        fields = ["name", "phone", "city", "area", "login_destination"]
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name", "placeholder": "Your name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "placeholder": "+919876543210"}),
            "area": forms.TextInput(attrs={"placeholder": "Area or society"}),
        }

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        if BlockedPhone.objects.filter(phone=phone).exists():
            raise forms.ValidationError("This phone number cannot be used on GreenVasa.")
        if SellerProfile.objects.filter(phone=phone).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This phone number is already linked to another account.")
        return phone

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        m_settings = get_marketplace_settings()
        if m_settings.signup_limited_to_enabled_cities:
            self.fields["city"].queryset = City.objects.filter(is_active=True)
        else:
            self.fields["city"].queryset = City.objects.all()
        self.fields["city"].empty_label = "Choose your city"
        self.fields["name"].required = True
        self.fields["area"].required = True
        self.fields["city"].required = True
        self.fields["login_destination"].required = False
        self.fields["login_destination"].label = "After login, open"
        for field in self.fields.values():
            field.widget.attrs["class"] = "field-control"

    def clean_login_destination(self):
        return (
            self.cleaned_data.get("login_destination")
            or self.instance.login_destination
            or SellerProfile.LoginDestination.HOME
        )


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if not data:
            return []
        if isinstance(data, (list, tuple)):
            return [super().clean(item, initial) for item in data]
        return [super().clean(data, initial)]


class ListingForm(forms.ModelForm):
    new_category = forms.CharField(
        required=False,
        max_length=60,
        label="Or add a new category",
        help_text="If none of the categories fit, enter a new category name.",
        widget=forms.TextInput(attrs={"placeholder": "For example, Musical instruments"}),
    )
    images = MultipleFileField(
        required=False,
        widget=MultipleFileInput(attrs={"accept": ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"}),
        help_text="Add up to 5 photos for this listing. Account limits count listings (posts), not photos. JPG, PNG or WebP; maximum 8 MB each.",
    )

    class Meta:
        model = Listing
        fields = [
            "category",
            "title",
            "description",
            "price",
            "condition",
            "area",
            "vehicle_brand",
            "vehicle_model",
            "vehicle_year",
            "vehicle_km_driven",
            "vehicle_fuel_type",
            "vehicle_owners",
            "item_brand",
            "item_age",
            "item_warranty",
        ]
        labels = {
            "item_brand": "Brand (optional)",
            "item_age": "How old is it? (optional)",
            "item_warranty": "Warranty left (optional)",
        }
        help_texts = {
            "price": "Enter 0 if you’re giving this item away for free.",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "price": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "vehicle_year": forms.NumberInput(attrs={"min": 1900, "max": timezone.now().year + 1}),
            "vehicle_km_driven": forms.NumberInput(attrs={"min": 0}),
            "vehicle_owners": forms.NumberInput(attrs={"min": 1}),
        }

    def __init__(self, *args, city, **kwargs):
        super().__init__(*args, **kwargs)
        self.city = city
        category_field = self.fields["category"]
        category_field.required = False
        category_queryset = category_field.queryset.filter(is_active=True, parent__isnull=True)
        if self.instance.pk and self.instance.category_id:
            category_queryset = category_queryset | category_field.queryset.filter(
                pk=self.instance.category_id,
                is_active=True,
            )
        category_field.queryset = category_queryset
        selected_category_id = (
            self.data.get(self.add_prefix("category"))
            if self.is_bound
            else self.initial.get("category", self.instance.category_id)
        )
        try:
            selected_category = category_field.to_python(selected_category_id)
        except forms.ValidationError:
            selected_category = None
        category_slug = selected_category.slug if selected_category else ""
        self.selected_category_slug = category_slug
        self.fields["condition"].required = category_slug not in {"pets", "services", "wanted"}
        if category_slug == "wanted":
            self.fields["condition"].label = "Preferred condition (optional)"
            self.fields["condition"].help_text = "Choose a preferred condition, or leave this blank."
        if category_slug == "services":
            self.fields["price"].label = "Service fee"
        elif category_slug == "wanted":
            self.fields["price"].label = "Budget / offer"
            self.fields["price"].help_text = "Enter 0 if you are flexible about the budget."
        if category_slug == "free":
            self.fields["price"].required = False
        remaining = max(0, 5 - self.instance.images.count()) if self.instance.pk else 5
        self.fields["images"].help_text = (
            f"Add up to {remaining} more photos (maximum 5 total). Account post limits count listings, not photos. JPG, PNG or WebP; maximum 8 MB each."
        )
        for field in self.fields.values():
            field.widget.attrs["class"] = "field-control"
        if self.is_bound:
            getlist = getattr(self.data, "getlist", lambda key: [])
            self.detail_rows = list(zip(getlist("detail_label"), getlist("detail_value")))
        elif self.instance.pk:
            self.detail_rows = [(d.label, d.value) for d in self.instance.details.all()]
        else:
            self.detail_rows = []

    MAX_DETAILS = 8

    def clean_details(self):
        cleaned = []
        for label, value in self.detail_rows:
            label, value = label.strip(), value.strip()
            if not label and not value:
                continue
            if not label or not value:
                raise forms.ValidationError("Each custom detail needs both a name and a value.")
            if len(label) > 40 or len(value) > 100:
                raise forms.ValidationError("Custom detail names are limited to 40 characters and values to 100.")
            validate_listing_text(f"{label} {value}")
            cleaned.append((label, value))
        if len(cleaned) > self.MAX_DETAILS:
            raise forms.ValidationError(f"Add no more than {self.MAX_DETAILS} custom details.")
        return cleaned

    def save_details(self, listing):
        listing.details.all().delete()
        ListingDetail.objects.bulk_create(
            ListingDetail(listing=listing, label=label, value=value) for label, value in self.cleaned_details
        )

    def clean(self):
        cleaned_data = super().clean()
        try:
            self.cleaned_details = self.clean_details()
        except forms.ValidationError as error:
            self.cleaned_details = []
            self.add_error(None, error)
        for field in ("title", "description", "area",         "vehicle_brand", "vehicle_model", "item_brand", "item_age", "item_warranty"):
            value = cleaned_data.get(field)
            if value:
                try:
                    validate_listing_text(value)
                except forms.ValidationError as error:
                    self.add_error(field, error)
        category = cleaned_data.get("category")
        new_category = (cleaned_data.get("new_category") or "").strip()
        if new_category:
            try:
                validate_listing_text(new_category)
            except forms.ValidationError as error:
                self.add_error("new_category", error)
            existing_category = Category.objects.filter(
                name__iexact=new_category, is_active=True, parent__isnull=True
            ).first()
            if existing_category:
                cleaned_data["category"] = category = existing_category
        elif not category:
            self.add_error("category", "Choose a category or enter a new one.")
        if category and category.slug == "free":
            cleaned_data["price"] = 0
        if category and category.slug in {"pets", "services"}:
            cleaned_data["condition"] = ""
        if category and category.slug == "vehicles":
            vehicle_fields = {
                "vehicle_brand": "Brand",
                "vehicle_model": "Model",
                "vehicle_year": "Year",
                "vehicle_km_driven": "Kilometres driven",
                "vehicle_fuel_type": "Fuel type",
                "vehicle_owners": "Number of owners",
            }
            for field, label in vehicle_fields.items():
                if cleaned_data.get(field) in (None, ""):
                    self.add_error(field, f"{label} is required for vehicle listings.")
        return cleaned_data

    def save(self, commit=True):
        listing = super().save(commit=False)
        new_category = (self.cleaned_data.get("new_category") or "").strip()
        if new_category:
            category = Category.objects.filter(
                name__iexact=new_category, is_active=True, parent__isnull=True
            ).first()
            if category is None:
                base_slug = slugify(new_category)[:60].strip("-") or "category"
                slug = base_slug
                suffix = 2
                while Category.objects.filter(slug=slug).exists():
                    ending = f"-{suffix}"
                    slug = f"{base_slug[:60 - len(ending)]}{ending}"
                    suffix += 1
                category = Category.objects.create(
                    name=new_category,
                    slug=slug,
                    icon="📦",
                    position=999,
                )
            listing.category = category
        if commit:
            listing.save()
            self.save_m2m()
        return listing

    def clean_images(self):
        images = self.cleaned_data["images"]
        existing_count = self.instance.images.count() if self.instance.pk else 0
        if existing_count + len(images) > 5:
            raise forms.ValidationError("A listing can have no more than 5 photos total.")
        if not existing_count and not images:
            raise forms.ValidationError("Add at least one photo.")
        for image in images:
            if image.size > 8 * 1024 * 1024:
                raise forms.ValidationError(f"{image.name} is larger than 8 MB.")
            try:
                with Image.open(image) as decoded:
                    if decoded.format not in {"JPEG", "PNG", "WEBP"}:
                        raise forms.ValidationError(f"{image.name} must be a JPG, PNG or WebP image.")
                    decoded.verify()
            except (UnidentifiedImageError, OSError):
                raise forms.ValidationError(f"{image.name} is not a valid image.") from None
            image.seek(0)
        return images
