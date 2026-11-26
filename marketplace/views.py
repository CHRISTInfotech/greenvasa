from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from urllib.parse import quote

from .forms import ListingForm, LoginForm, MarketplaceReportForm, ProfileForm, SignupForm
from .models import (
    Area,
    BlockedEmail,
    Category,
    City,
    ContactedSeller,
    EmailOTP,
    Favorite,
    GoogleIdentity,
    Listing,
    ListingFlagTerm,
    ListingImage,
    MarketplaceReport,
    SellerProfile,
    get_marketplace_settings,
)
from .moderation import update_listing_review_flags
from .alerts import notify_alert_subscribers, subscription_from_token
from .models import AlertSubscription
from .rate_limit import (
    is_listing_creation_rate_limited,
    is_otp_request_rate_limited,
    is_otp_verify_rate_limited,
    record_listing_creation,
    record_otp_request,
    record_otp_verify_failure,
)


def _email_blocked(email):
    if BlockedEmail.objects.filter(email__iexact=email).exists():
        return True
    return SellerProfile.objects.filter(user__email__iexact=email, blocked=True).exists()


def _profile_complete(profile):
    return bool(profile.name and profile.city_id and profile.phone)


def _city_or_404(city_slug):
    return get_object_or_404(City, slug=city_slug, is_active=True)


def _home_categories():
    return Category.objects.filter(is_active=True, parent__isnull=True)


def _listing_category_slugs():
    return dict(Category.objects.filter(is_active=True).values_list("pk", "slug"))


def _visible_home_categories(active_category=None):
    categories = list(_home_categories()[:8])
    if active_category and active_category.parent_id and active_category.parent not in categories:
        categories.append(active_category.parent)
    elif active_category and not active_category.parent_id and active_category not in categories:
        categories.append(active_category)
    return categories


def _paginate(request, listings, per_page=24):
    paginator = Paginator(listings, per_page)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_params = request.GET.copy()
    previous_url = ""
    next_url = ""
    if page_obj.has_previous():
        page_params["page"] = page_obj.previous_page_number()
        previous_url = f"?{page_params.urlencode()}"
    if page_obj.has_next():
        page_params["page"] = page_obj.next_page_number()
        next_url = f"?{page_params.urlencode()}"
    page_links = []
    for page_number in paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1):
        if isinstance(page_number, int):
            page_params = request.GET.copy()
            page_params["page"] = page_number
            page_links.append(
                {
                    "number": page_number,
                    "url": f"?{page_params.urlencode()}",
                    "current": page_number == page_obj.number,
                }
            )
        else:
            page_links.append({"ellipsis": True})
    return page_obj, previous_url, next_url, page_links


def home(request):
    city = City.objects.filter(slug="lavasa", is_active=True).first()
    if city is None:
        city = City.objects.filter(is_active=True).first()
    if not city:
        return render(request, "marketplace/no_cities.html", status=503)
    return city_home(request, city.slug)


def _apply_keyword_search(listings, search):
    for word in search.split()[:6]:
        listings = listings.filter(
            Q(title__icontains=word)
            | Q(description__icontains=word)
            | Q(category__name__icontains=word)
            | Q(area__icontains=word)
            | Q(vehicle_brand__icontains=word)
            | Q(vehicle_model__icontains=word)
            | Q(item_brand__icontains=word)
            | Q(details__value__icontains=word)
        )
    return listings.distinct()


def city_home(request, city_slug):
    city = _city_or_404(city_slug)
    category_slug = request.GET.get("category", "")
    search = request.GET.get("q", "").strip()[:100]
    listings = Listing.objects.filter(
        city=city, status__in=(Listing.Status.ACTIVE, Listing.Status.SOLD)
    ).select_related("category", "seller")
    active_category = None
    if category_slug:
        active_category = get_object_or_404(Category, slug=category_slug, is_active=True)
        category_ids = [active_category.pk]
        if not active_category.parent_id:
            category_ids.extend(
                active_category.subcategories.filter(is_active=True).values_list("pk", flat=True)
            )
        listings = listings.filter(category_id__in=category_ids)
    if search:
        listings = _apply_keyword_search(listings, search)
    min_price = request.GET.get("min_price", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    area = request.GET.get("area", "").strip()[:100]
    condition = request.GET.get("condition", "").strip()
    if min_price.isdigit():
        listings = listings.filter(price__gte=int(min_price))
    if max_price.isdigit():
        listings = listings.filter(price__lte=int(max_price))
    if area:
        listings = listings.filter(area__icontains=area)
    if condition in Listing.Condition.values:
        listings = listings.filter(condition=condition)
    page_obj, previous_url, next_url, page_links = _paginate(request, listings, per_page=10)
    page_obj.object_list = page_obj.object_list.prefetch_related("images")
    favorite_ids = set()
    if request.user.is_authenticated:
        favorite_ids = set(
            Favorite.objects.filter(user=request.user, listing__in=page_obj.object_list).values_list(
                "listing_id", flat=True
            )
        )
    context = {
        "city": city,
        "societies": Area.objects.filter(city=city, is_active=True),
        "listings": page_obj.object_list,
        "page_obj": page_obj,
        "previous_url": previous_url,
        "next_url": next_url,
        "page_links": page_links,
        "categories": _visible_home_categories(active_category),
        "has_more_categories": _home_categories().count() > 8,
        "active_category": active_category,
        "search_query": search,
        "filters": {
            "min_price": min_price,
            "max_price": max_price,
            "area": area,
            "condition": condition,
        },
        "favorite_ids": favorite_ids,
        "condition_choices": Listing.Condition.choices,
    }
    if request.user.is_authenticated:
        user_listings = Listing.objects.filter(seller__user=request.user)
        contacted_count = ContactedSeller.objects.filter(user=request.user).count()
        context.update(
            {
                "has_marketplace_activity": user_listings.exists() or contacted_count > 0,
                "home_active_listing_count": user_listings.filter(status=Listing.Status.ACTIVE).count(),
                "home_contacted_seller_count": contacted_count,
            }
        )
    if request.headers.get("HX-Request") == "true":
        return render(request, "marketplace/browse.html", context)
    return render(
        request,
        "marketplace/home.html",
        context,
    )


def categories_index(request):
    city = None
    if request.user.is_authenticated:
        profile = getattr(request.user, "seller_profile", None)
        if profile and profile.city_id and profile.city.is_active:
            city = profile.city
    if city is None:
        city = City.objects.filter(slug="lavasa", is_active=True).first()
    if city is None:
        city = City.objects.filter(is_active=True).first()
    if city is None:
        return render(request, "marketplace/no_cities.html", status=503)
    categories = _home_categories().prefetch_related(
        Prefetch("subcategories", queryset=Category.objects.filter(is_active=True))
    )
    search = request.GET.get("q", "").strip()[:100]
    category_slug = request.GET.get("category", "").strip()
    min_price = request.GET.get("min_price", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    active_category = None
    listings = Listing.objects.filter(
        city=city, status__in=(Listing.Status.ACTIVE, Listing.Status.SOLD)
    ).select_related("category", "seller")
    if category_slug:
        active_category = get_object_or_404(Category, slug=category_slug, is_active=True)
        category_ids = [active_category.pk]
        if not active_category.parent_id:
            category_ids.extend(active_category.subcategories.filter(is_active=True).values_list("pk", flat=True))
        listings = listings.filter(category_id__in=category_ids)
    if search:
        listings = _apply_keyword_search(listings, search)
    if min_price.isdigit():
        listings = listings.filter(price__gte=int(min_price))
    if max_price.isdigit():
        listings = listings.filter(price__lte=int(max_price))
    show_listing_results = bool(search or category_slug or min_price or max_price)
    page_obj = None
    previous_url = next_url = ""
    page_links = []
    favorite_ids = set()
    if show_listing_results:
        page_obj, previous_url, next_url, page_links = _paginate(request, listings)
        page_obj.object_list = page_obj.object_list.prefetch_related("images")
        if request.user.is_authenticated:
            favorite_ids = set(
                Favorite.objects.filter(user=request.user, listing__in=page_obj.object_list).values_list(
                    "listing_id", flat=True
                )
            )
    return render(
        request,
        "marketplace/categories.html",
        {
            "city": city,
            "categories": categories,
            "search_query": search,
            "active_category": active_category,
            "filters": {"min_price": min_price, "max_price": max_price},
            "show_listing_results": show_listing_results,
            "category_index_page": True,
            "page_title": "Search results",
            "listings": page_obj.object_list if page_obj else [],
            "page_obj": page_obj,
            "previous_url": previous_url,
            "next_url": next_url,
            "page_links": page_links,
            "favorite_ids": favorite_ids,
        },
    )


def category_listings(request, city_slug, category_slug):
    city = _city_or_404(city_slug)
    category = get_object_or_404(Category, slug=category_slug, is_active=True)
    category_ids = [category.pk]
    if not category.parent_id:
        category_ids.extend(category.subcategories.filter(is_active=True).values_list("pk", flat=True))
    listings = Listing.objects.filter(
        city=city,
        category_id__in=category_ids,
        status__in=(Listing.Status.ACTIVE, Listing.Status.SOLD),
    ).select_related("category", "seller").prefetch_related("images")
    search = request.GET.get("q", "").strip()[:100]
    if search:
        listings = _apply_keyword_search(listings, search)
    min_price = request.GET.get("min_price", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    area = request.GET.get("area", "").strip()[:100]
    condition = request.GET.get("condition", "").strip()
    if min_price.isdigit():
        listings = listings.filter(price__gte=int(min_price))
    if max_price.isdigit():
        listings = listings.filter(price__lte=int(max_price))
    if area:
        listings = listings.filter(area__icontains=area)
    if condition in Listing.Condition.values:
        listings = listings.filter(condition=condition)
    favorite_ids = set()
    if request.user.is_authenticated:
        favorite_ids = set(Favorite.objects.filter(user=request.user).values_list("listing_id", flat=True))
    page_obj, previous_url, next_url, page_links = _paginate(request, listings, per_page=10)
    page_obj.object_list = page_obj.object_list.prefetch_related("images")
    context = {
        "city": city,
        "societies": Area.objects.filter(city=city, is_active=True),
        "listings": page_obj.object_list,
        "page_obj": page_obj,
        "previous_url": previous_url,
        "next_url": next_url,
        "page_links": page_links,
        "categories": _visible_home_categories(category),
        "has_more_categories": _home_categories().count() > 8,
        "active_category": category,
        "search_query": search,
        "filters": {"min_price": min_price, "max_price": max_price, "area": area, "condition": condition},
        "favorite_ids": favorite_ids,
        "condition_choices": Listing.Condition.choices,
    }
    if request.headers.get("HX-Request") == "true":
        return render(request, "marketplace/browse.html", context)
    return render(request, "marketplace/home.html", context)


def _get_privacy_consent(profile, session):
    if hasattr(profile, "privacy_policy_agreed_at") and profile.privacy_policy_agreed_at:
        return profile.privacy_policy_agreed_at, getattr(profile, "privacy_policy_version", "1.0")
    s_val = session.get("privacy_policy_agreed_at")
    if s_val:
        try:
            return datetime.fromisoformat(s_val), session.get("privacy_policy_version", "1.0")
        except Exception:
            pass
    if profile and getattr(profile, "moderation_notes", None) and "CONSENT_PRIVACY:" in profile.moderation_notes:
        import re
        m = re.search(r"CONSENT_PRIVACY:v([\d\.]+):([^\s;]+)", profile.moderation_notes)
        if m:
            ver = m.group(1)
            iso = m.group(2)
            try:
                dt = datetime.fromisoformat(iso)
                return dt, ver
            except Exception:
                pass
    return None, None


def _set_privacy_consent(profile, session, agreed=True, version="1.0"):
    import re
    if agreed:
        now = timezone.now()
        session["privacy_policy_agreed_at"] = now.isoformat()
        session["privacy_policy_version"] = version
        if profile:
            notes = re.sub(r"CONSENT_PRIVACY:[^\s;]+;?", "", profile.moderation_notes or "")
            profile.moderation_notes = (notes.strip() + f" CONSENT_PRIVACY:v{version}:{now.isoformat()};").strip()
            profile.save(update_fields=["moderation_notes"])
    else:
        session.pop("privacy_policy_agreed_at", None)
        session.pop("privacy_policy_version", None)
        if profile and profile.moderation_notes:
            profile.moderation_notes = re.sub(r"CONSENT_PRIVACY:[^\s;]+;?", "", profile.moderation_notes).strip()
            profile.save(update_fields=["moderation_notes"])

def listing_detail(request, city_slug, category_slug, listing_slug, listing_id):
    listing = get_object_or_404(
        Listing.objects.select_related("city", "category", "seller", "seller__user").prefetch_related("images"),
        pk=listing_id,
        city__slug=city_slug,
        category__slug=category_slug,
        status__in=(Listing.Status.ACTIVE, Listing.Status.SOLD),
    )
    if listing.slug != listing_slug:
        return redirect(listing.get_absolute_url(), permanent=True)
    absolute_share_url = request.build_absolute_uri(listing.get_absolute_url())
    user_profile = getattr(request.user, "seller_profile", None) if request.user.is_authenticated else None
    user_agreed_at, _ = _get_privacy_consent(user_profile, request.session)
    user_has_consented = (user_agreed_at is not None)

    return render(
        request,
        "marketplace/listing_detail.html",
        {
            "listing": listing,
            "can_contact": request.user.is_authenticated and user_has_consented,
            "user_has_consented": user_has_consented,
            "is_favorite": request.user.is_authenticated
            and Favorite.objects.filter(user=request.user, listing=listing).exists(),
            "share_url": absolute_share_url,
        },
    )


@login_required
def contact_listing(request, listing_id, method):
    if request.method != "POST" or method not in ContactedSeller.Method.values:
        raise Http404
    listing = get_object_or_404(
        Listing.objects.select_related("seller"),
        pk=listing_id,
        status=Listing.Status.ACTIVE,
    )
    if listing.seller.user_id == request.user.pk or not listing.seller.phone:
        messages.error(request, "This seller cannot be contacted from GreenVasa.")
        return redirect(listing.get_absolute_url())

    ContactedSeller.objects.update_or_create(
        user=request.user,
        listing=listing,
        defaults={"method": method},
    )
    phone = "".join(character for character in listing.seller.phone if character.isdigit())
    if method == ContactedSeller.Method.WHATSAPP:
        target = f"https://wa.me/{phone}?text={quote(f'Hi, I saw your {listing.title} listing on GreenVasa.')}"
        return redirect(target)

    response = HttpResponse(status=302)
    response["Location"] = f"tel:+{phone}"
    return response


def seller_public_profile(request, seller_id):
    seller = get_object_or_404(
        SellerProfile.objects.select_related("city", "user"),
        pk=seller_id,
        blocked=False,
    )
    listings = (
        Listing.objects.filter(seller=seller, status__in=(Listing.Status.ACTIVE, Listing.Status.SOLD))
        .select_related("category", "seller")
    )
    page_obj, previous_url, next_url, page_links = _paginate(request, listings)
    page_obj.object_list = page_obj.object_list.prefetch_related("images")
    favorite_ids = set()
    if request.user.is_authenticated:
        favorite_ids = set(
            Favorite.objects.filter(user=request.user, listing__in=page_obj.object_list).values_list(
                "listing_id", flat=True
            )
        )
    return render(
        request,
        "marketplace/seller_profile.html",
        {
            "seller": seller,
            "listings": page_obj.object_list,
            "page_obj": page_obj,
            "previous_url": previous_url,
            "next_url": next_url,
            "page_links": page_links,
            "city": seller.city,
            "favorite_ids": favorite_ids,
            "page_title": f"Listings by {seller.name or 'GreenVasa neighbour'}",
        },
    )


@login_required
def create_listing(request, city_slug):
    city = _city_or_404(city_slug)
    profile, _ = SellerProfile.objects.get_or_create(user=request.user, defaults={"name": request.user.first_name})
    if not _profile_complete(profile):
        messages.info(request, "Complete your profile before posting an item.")
        return redirect("profile_setup")
    if profile.city_id != city.pk:
        raise Http404
    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES, city=city)
        if form.is_valid():
            if request.POST.get("accept_privacy"):
                _set_privacy_consent(profile, request.session, agreed=True, version="1.0")
            with transaction.atomic():
                profile = SellerProfile.objects.select_for_update().get(pk=profile.pk)
                if profile.safety_hold:
                    form.add_error(None, "Your account is under a safety review. Contact GreenVasa support before posting.")
                elif is_listing_creation_rate_limited(request, profile)[0]:
                    form.add_error(None, is_listing_creation_rate_limited(request, profile)[1])
                else:
                    m_settings = get_marketplace_settings()
                    limit = m_settings.get_new_seller_limit()
                    window_days = m_settings.get_new_seller_window_days()
                    window = timedelta(days=window_days)
                    new_seller_deadline = profile.created_at + window
                    recent_listing_count = profile.listings.count()
                    if timezone.now() < new_seller_deadline and recent_listing_count >= limit:
                        form.add_error(
                            None,
                            f"New accounts can post up to {limit} listings in their first "
                            f"{window_days} days. This limit counts listings (posts), not photos, and your account has reached it.",
                        )
                    else:
                        listing = form.save(commit=False)
                        listing.city = city
                        listing.seller = profile
                        listing.status = Listing.Status.ACTIVE
                        update_listing_review_flags(listing)
                        listing.save()
                        record_listing_creation(request, profile)
                        for image in form.cleaned_data["images"]:
                            ListingImage.objects.create(listing=listing, image=image)
                        form.save_details(listing)
                        if not listing.flagged_for_review:
                            base_url = request.build_absolute_uri("/").rstrip("/")
                            transaction.on_commit(lambda: notify_alert_subscribers(listing, base_url))
                        if listing.flagged_for_review:
                            messages.success(
                                request,
                                "Your item is live and in safety review. Logged-in neighbours can now view your contact details (phone and name) to connect with you about this item.",
                            )
                        else:
                            messages.success(
                                request,
                                "Your item is now live! Logged-in neighbours can view your contact details (phone and name) to call or WhatsApp you about this listing.",
                            )
                        return redirect(listing.get_absolute_url())
    else:
        form = ListingForm(city=city, initial={"area": profile.area})
    return render(
        request,
        "marketplace/listing_form.html",
        {
            "form": form,
            "city": city,
            "contact_phone": profile.phone,
            "has_privacy_consent": (_get_privacy_consent(profile, request.session)[0] is not None),
            "vehicle_category_id": Category.objects.filter(slug="vehicles").values_list("pk", flat=True).first(),
            "listing_category_slugs": _listing_category_slugs(),
        },
    )


@login_required
def profile_setup(request):
    profile, _ = SellerProfile.objects.get_or_create(user=request.user, defaults={"name": request.user.first_name})
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "accept_privacy":
            _set_privacy_consent(profile, request.session, agreed=True, version="1.0")
            messages.success(request, "Privacy Policy accepted.")
            return redirect("profile_setup")
        elif action == "withdraw_consent":
            _set_privacy_consent(profile, request.session, agreed=False)
            messages.warning(request, "Privacy Policy consent withdrawn. Details hidden and listings paused.")
            return redirect("profile_setup")

        form = ProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            request.user.first_name = form.cleaned_data["name"]
            request.user.save(update_fields=["first_name"])
            messages.success(request, "Your profile is ready.")
            next_url = request.session.pop("login_next", "")
            profile_setup_after_login = request.session.pop("profile_setup_after_login", False)
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            if profile_setup_after_login:
                return redirect(_profile_login_destination(profile))
            return redirect("home")
    else:
        form = ProfileForm(instance=profile)

    agreed_at, version = _get_privacy_consent(profile, request.session)
    profile.privacy_policy_agreed_at = agreed_at
    profile.privacy_policy_version = version or "1.0"

    return render(request, "marketplace/profile_form.html", {"form": form, "profile": profile})


@login_required
def my_alerts(request):
    city = City.objects.filter(is_active=True).first()
    if request.method == "POST" and city:
        category = Category.objects.filter(slug=request.POST.get("category", "")).first()
        keyword = request.POST.get("keyword", "").strip()[:60]
        if request.user.alerts.count() >= 10:
            messages.error(request, "You can have up to 10 alerts. Remove one first.")
        else:
            AlertSubscription.objects.get_or_create(user=request.user, city=city, category=category, keyword=keyword)
            messages.success(request, "Alert saved. We will email you when a match is posted.")
        return redirect("my_alerts")
    return render(
        request,
        "marketplace/my_alerts.html",
        {"alerts": request.user.alerts.select_related("category", "city"), "categories": Category.objects.all(), "city": city},
    )


@login_required
def delete_alert(request, alert_id):
    if request.method == "POST":
        request.user.alerts.filter(pk=alert_id).delete()
        messages.success(request, "Alert removed.")
    return redirect("my_alerts")


def alert_unsubscribe(request, token):
    subscription = subscription_from_token(token)
    if subscription and request.method == "POST":
        subscription.delete()
        return render(request, "marketplace/alert_stopped.html")
    return render(request, "marketplace/alert_stopped.html", {"confirm": subscription})


@login_required
def my_listings(request):
    listings = (
        Listing.objects.filter(seller__user=request.user)
        .select_related("city", "category")
        .prefetch_related("images")
        .order_by("-created_at", "-pk")
    )
    page_obj, previous_url, next_url, page_links = _paginate(request, listings)
    return render(
        request,
        "marketplace/my_listings.html",
        {
            "listings": page_obj.object_list,
            "page_obj": page_obj,
            "previous_url": previous_url,
            "next_url": next_url,
            "page_links": page_links,
        },
    )
@login_required
def user_dashboard(request):
    now = timezone.now()
    profile, _ = SellerProfile.objects.get_or_create(
        user=request.user,
        defaults={"name": request.user.first_name},
    )
    listings = (
        Listing.objects.filter(seller__user=request.user)
        .select_related("city", "category")
        .prefetch_related("images")
    )
    saved_items = (
        Listing.objects.filter(favorited_by__user=request.user, status=Listing.Status.ACTIVE)
        .select_related("city", "category", "seller")
        .prefetch_related("images")
    )
    contacts = (
        ContactedSeller.objects.filter(user=request.user)
        .select_related("listing__city", "listing__category", "listing__seller")
        .order_by("-contacted_at")[:8]
    )
    context = {
        "active_listings": listings.filter(status=Listing.Status.ACTIVE),
        "sold_listings": listings.filter(status=Listing.Status.SOLD),
        "hidden_listings": listings.filter(status=Listing.Status.HIDDEN),
        "expiring_listings": listings.filter(
            status=Listing.Status.ACTIVE,
            expires_at__gte=now,
            expires_at__lte=now + timedelta(days=7),
        ),
        "saved_items": saved_items[:6],
        "contacted_sellers": contacts,
        "my_reports": MarketplaceReport.objects.filter(reporter=request.user)
        .select_related("listing", "target_user")
        .order_by("-created_at")[:6],
        "stats": {
            "active": listings.filter(status=Listing.Status.ACTIVE).count(),
            "sold": listings.filter(status=Listing.Status.SOLD).count(),
            "saved": saved_items.count(),
            "contacted": ContactedSeller.objects.filter(user=request.user).count(),
        },
        "dashboard_now": now,
        "profile": profile,
    }
    return render(request, "marketplace/user_dashboard.html", context)


@login_required
def renew_listing(request, listing_id):
    if request.method != "POST":
        raise Http404
    listing = get_object_or_404(Listing, pk=listing_id, seller__user=request.user)
    if listing.status == Listing.Status.SOLD:
        messages.error(request, "Sold listings cannot be renewed.")
    elif listing.seller.safety_hold:
        messages.error(request, "Your account is under safety review. An admin must clear the review before renewing listings.")
    else:
        listing.status = Listing.Status.ACTIVE
        listing.expires_at = timezone.now() + timedelta(days=30)
        listing.save(update_fields=["status", "expires_at", "updated_at"])
        messages.success(request, "Your listing is active for another 30 days.")
    return redirect(_safe_next(request, request.POST.get("next", "")) or "user_dashboard")


@login_required
def edit_listing(request, listing_id, city_slug=None):
    listing = get_object_or_404(Listing, pk=listing_id, seller__user=request.user)
    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES, instance=listing, city=listing.city)
        if form.is_valid():
            listing = form.save()
            update_listing_review_flags(listing)
            listing.save(update_fields=["flagged_for_review", "review_flag_terms", "updated_at"])
            for image in form.cleaned_data["images"]:
                ListingImage.objects.create(listing=listing, image=image)
            form.save_details(listing)
            messages.success(request, "Your listing has been updated.")
            return redirect("my_listings")
    else:
        form = ListingForm(instance=listing, city=listing.city)
    return render(
        request,
        "marketplace/listing_form.html",
        {
            "form": form,
            "city": listing.city,
            "listing": listing,
            "contact_phone": listing.seller.phone,
            "has_privacy_consent": (_get_privacy_consent(listing.seller, request.session)[0] is not None),
            "existing_image_count": listing.images.count(),
            "vehicle_category_id": Category.objects.filter(slug="vehicles").values_list("pk", flat=True).first(),
            "listing_category_slugs": _listing_category_slugs(),
        },
    )


@login_required
def delete_listing(request, listing_id):
    listing = get_object_or_404(Listing, pk=listing_id, seller__user=request.user)
    if request.method != "POST":
        raise Http404
    listing.delete()
    messages.success(request, "Your listing was deleted.")
    return redirect("my_listings")


@login_required
def update_listing_status(request, listing_id, status):
    listing = get_object_or_404(Listing, pk=listing_id, seller__user=request.user)
    if request.method != "POST" or status not in {Listing.Status.SOLD, Listing.Status.HIDDEN, Listing.Status.ACTIVE}:
        raise Http404
    if status == Listing.Status.ACTIVE and listing.seller.safety_hold:
        messages.error(request, "Your account is under safety review. An admin must clear the review before listings can be reactivated.")
        return redirect("my_listings")
    listing.status = status
    update_fields = ["status", "updated_at"]
    if status == Listing.Status.ACTIVE:
        listing.expires_at = timezone.now() + timedelta(days=30)
        update_fields.append("expires_at")
    listing.save(update_fields=update_fields)
    messages.success(request, f"Listing marked as {listing.get_status_display().lower()}.")
    return redirect(_safe_next(request, request.POST.get("next", "")) or "my_listings")


@login_required
def toggle_favorite(request, listing_id):
    if request.method != "POST":
        raise Http404
    listing = get_object_or_404(Listing, pk=listing_id, status=Listing.Status.ACTIVE)
    favorite, created = Favorite.objects.get_or_create(user=request.user, listing=listing)
    if not created:
        favorite.delete()
    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "marketplace/favorite_button.html",
            {"listing": listing, "is_favorite": created},
        )
    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect(listing.get_absolute_url())


@login_required
def report_listing(request, listing_id):
    listing = get_object_or_404(Listing.objects.select_related("seller__user"), pk=listing_id)
    if listing.seller.user_id == request.user.pk:
        messages.error(request, "You cannot report your own listing.")
        return redirect("my_listings")
    return _report_target(
        request,
        MarketplaceReport.ReportType.LISTING,
        target_user=listing.seller.user,
        listing=listing,
    )


@login_required
def report_seller(request, seller_id):
    seller = get_object_or_404(SellerProfile.objects.select_related("user"), pk=seller_id)
    if seller.user_id == request.user.pk:
        messages.error(request, "You cannot report your own profile.")
        return redirect("profile_setup")
    return _report_target(request, MarketplaceReport.ReportType.SELLER, target_user=seller.user)


@login_required
def report_buyer(request):
    if not SellerProfile.objects.filter(user=request.user).exists():
        messages.error(request, "Only sellers can submit a buyer report.")
        return redirect("home")
    return _report_target(request, MarketplaceReport.ReportType.BUYER)


def _report_target(request, report_type, target_user=None, listing=None):
    if request.method == "POST":
        form = MarketplaceReportForm(request.POST, request.FILES, report_type=report_type)
        if form.is_valid():
            target_phone = ""
            if report_type == MarketplaceReport.ReportType.BUYER:
                target_phone = form.cleaned_data["target_phone"]
                profile = SellerProfile.objects.filter(phone=target_phone).first()
                target_user = profile.user if profile else None
                if target_user and target_user.pk == request.user.pk:
                    form.add_error("target_phone", "You cannot report your own account.")
            if not form.errors:
                already_reported = MarketplaceReport.objects.filter(reporter=request.user)
                if target_user:
                    already_reported = already_reported.filter(target_user=target_user)
                elif target_phone:
                    already_reported = already_reported.filter(target_phone=target_phone)
                if already_reported.exists():
                    form.add_error(None, "You have already submitted a report about this person.")
                else:
                    report = form.save(commit=False)
                    report.reporter = request.user
                    report.report_type = report_type
                    report.target_user = target_user
                    report.target_phone = target_phone
                    report.listing = listing
                    try:
                        with transaction.atomic():
                            report.save()
                            if report_type in {
                                MarketplaceReport.ReportType.LISTING,
                                MarketplaceReport.ReportType.SELLER,
                            } and target_user:
                                seller = SellerProfile.objects.select_for_update().filter(user=target_user).first()
                                if seller:
                                    reporter_count = (
                                        MarketplaceReport.objects.filter(
                                            target_user=target_user,
                                            report_type__in=[
                                                MarketplaceReport.ReportType.LISTING,
                                                MarketplaceReport.ReportType.SELLER,
                                            ],
                                        )
                                        .values("reporter_id")
                                        .distinct()
                                        .count()
                                    )
                                    if reporter_count >= get_marketplace_settings().get_seller_report_threshold():
                                        seller.safety_hold = True
                                        seller.save(update_fields=["safety_hold"])
                                        seller.listings.filter(status=Listing.Status.ACTIVE).update(
                                            status=Listing.Status.HIDDEN
                                        )
                    except IntegrityError:
                        form.add_error(None, "You have already submitted a report about this person.")
                    else:
                        messages.success(request, "Thank you. Your report has been sent to the GreenVasa safety team.")
                        return redirect(listing.get_absolute_url() if listing else "home")
    else:
        form = MarketplaceReportForm(report_type=report_type)
    return render(
        request,
        "marketplace/report_form.html",
        {
            "form": form,
            "report_type": report_type,
            "listing": listing,
            "target_user": target_user,
        },
    )


def about(request):
    return render(request, "marketplace/about.html")


def how_it_works(request):
    marketplace_settings = get_marketplace_settings()
    return render(
        request,
        "marketplace/how_it_works.html",
        {
            "new_seller_listing_limit": marketplace_settings.get_new_seller_limit(),
            "new_seller_window_days": marketplace_settings.get_new_seller_window_days(),
        },
    )


def faq(request):
    return how_it_works(request)


def contact(request):
    return render(request, "marketplace/contact.html")


def safety_tips(request):
    return render(request, "marketplace/safety_tips.html")


def community_rules(request):
    return render(request, "marketplace/community_rules.html")


def prohibited_items(request):
    return render(request, "marketplace/prohibited_items.html")


def terms(request):
    return render(request, "marketplace/terms.html")


def privacy(request):
    if request.method == "POST" and request.user.is_authenticated:
        if request.POST.get("action") == "accept_privacy":
            profile = getattr(request.user, "seller_profile", None)
            _set_privacy_consent(profile, request.session, agreed=True, version="1.0")
            messages.success(request, "Privacy Policy accepted.")
            next_url = request.POST.get("next") or request.GET.get("next") or "profile_setup"
            if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect("profile_setup")

    user_profile = getattr(request.user, "seller_profile", None) if request.user.is_authenticated else None
    agreed_at, version = _get_privacy_consent(user_profile, request.session)
    return render(request, "marketplace/privacy.html", {
        "is_accepted": (agreed_at is not None),
        "accepted_at": agreed_at,
        "policy_version": version or "1.0",
    })


def report_evidence(request, report_id):
    if (
        not request.user.is_authenticated
        or not request.user.is_staff
        or not request.user.has_perm("marketplace.view_marketplacereport")
    ):
        raise Http404
    report = get_object_or_404(MarketplaceReport, pk=report_id)
    if not report.proof:
        raise Http404
    as_attachment = request.GET.get("preview") != "1" and request.GET.get("inline") != "1"
    return FileResponse(
        report.proof.open("rb"),
        as_attachment=as_attachment,
        filename=f"report-{report.pk}-evidence.jpg",
        content_type="image/jpeg",
    )


@login_required
def favorites(request):
    listings = (
        Listing.objects.filter(favorited_by__user=request.user, status=Listing.Status.ACTIVE)
        .select_related("category", "seller")
    )
    page_obj, previous_url, next_url, page_links = _paginate(request, listings)
    page_obj.object_list = page_obj.object_list.prefetch_related("images")
    favorite_ids = set(page_obj.object_list.values_list("id", flat=True))
    return render(
        request,
        "marketplace/favorites.html",
        {
            "listings": page_obj.object_list,
            "page_obj": page_obj,
            "previous_url": previous_url,
            "next_url": next_url,
            "page_links": page_links,
            "favorite_ids": favorite_ids,
            "city": None,
            "page_title": "Your favourites",
        },
    )


def _safe_next(request, next_url):
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return next_url
    return ""


def _profile_login_destination(profile):
    if profile.login_destination == SellerProfile.LoginDestination.DASHBOARD:
        return "user_dashboard"
    return "home"


def login_view(request):
    if request.user.is_authenticated:
        if request.user.is_staff:
            return redirect("dashboard_index")
        profile, _ = SellerProfile.objects.get_or_create(
            user=request.user,
            defaults={"name": request.user.first_name},
        )
        return redirect(_profile_login_destination(profile))
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "POST":
        form = LoginForm(request.POST)
        limited, limit_message = is_otp_verify_rate_limited(request, "")
        if limited:
            form.add_error(None, limit_message)
        elif form.is_valid():
            email = form.cleaned_data["email"]
            if _email_blocked(email):
                form.add_error("email", "This email cannot create or access a GreenVasa account.")
            elif not request.POST.get("accept_privacy"):
                form.add_error(None, "Please accept the Terms of Use and Privacy Policy to log in.")
            else:
                account = get_user_model().objects.filter(email__iexact=email).first()
                if account is None:
                    account = get_user_model().objects.filter(username__iexact=email).first()
                user = authenticate(
                    request,
                    username=account.username if account else email,
                    email=email,
                    password=form.cleaned_data["password"],
                )
                if user is None:
                    if account and not account.has_usable_password():
                        form.add_error(
                            None,
                            "This account was created with Google. Please use 'Continue with Google' to log in, or reset your password.",
                        )
                    else:
                        record_otp_verify_failure(request)
                        form.add_error(None, "Email or password is not correct.")
                elif _safe_next(request, next_url).startswith(("/administration/", "/adminpanel/")) and not user.is_staff:
                    form.add_error(None, "This account does not have administrator access. Use a staff or superuser account.")
                else:
                    request.session["login_toast_set"] = True
                    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                    safe_next = _safe_next(request, next_url)
                    messages.success(
                        request,
                        "Welcome back! Terms of Use & Privacy Policy accepted. Your profile and contact details (name, phone and email) can now be viewed by other community members on GreenVasa.",
                        extra_tags="auth-toast",
                    )
                    if user.is_staff:
                        return redirect("dashboard_index")
                    profile, _ = SellerProfile.objects.get_or_create(user=user, defaults={"name": user.first_name})
                    _set_privacy_consent(profile, request.session, agreed=True, version="1.0")
                    if not _profile_complete(profile):
                        request.session["login_next"] = safe_next
                        request.session["profile_setup_after_login"] = True
                        return redirect("profile_setup")
                    return redirect(safe_next or _profile_login_destination(profile))
    else:
        form = LoginForm()
    return render(
        request,
        "marketplace/login.html",
        {"form": form, "next": next_url, "google_client_id": settings.GOOGLE_OAUTH_CLIENT_ID},
    )


@receiver(user_logged_in)
def _on_user_logged_in(sender, request, user, **kwargs):
    if not user or not user.is_authenticated:
        return
    profile, _ = SellerProfile.objects.get_or_create(user=user, defaults={"name": user.first_name or ""})
    session = getattr(request, "session", None)
    agreed_at, _ = _get_privacy_consent(profile, session)
    if not agreed_at:
        _set_privacy_consent(profile, session, agreed=True, version="1.0")
    if session is not None and not session.pop("login_toast_set", False):
        if hasattr(request, "_messages"):
            messages.success(
                request,
                "Welcome back! Terms of Use & Privacy Policy accepted. Your profile and contact details (name, phone and email) can now be viewed by other community members on GreenVasa.",
                extra_tags="auth-toast",
                fail_silently=True,
            )


def signup_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "POST":
        form = SignupForm(request.POST)
        limited, limit_message = is_otp_request_rate_limited(request, "signup")
        if limited:
            form.add_error(None, "Too many sign-ups from your network. Please try again in an hour.")
        elif form.is_valid():
            email = form.cleaned_data["email"]
            if _email_blocked(email):
                form.add_error("email", "This email cannot create or access a GreenVasa account.")
            elif not request.POST.get("accept_privacy"):
                form.add_error(None, "Please accept the Terms of Use and Privacy Policy to create an account.")
            else:
                user = get_user_model().objects.create_user(
                    username=email, email=email, password=form.cleaned_data["password1"]
                )
                sp, _ = SellerProfile.objects.get_or_create(user=user, defaults={"name": ""})
                _set_privacy_consent(sp, request.session, agreed=True, version="1.0")
                record_otp_request(request, "signup")
                request.session["login_toast_set"] = True
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                request.session["login_next"] = _safe_next(request, next_url)
                request.session["profile_setup_after_login"] = True
                messages.success(
                    request,
                    "Account created! Terms of Use & Privacy Policy accepted. Your profile and contact details (name, phone and email) can now be viewed by other community members on GreenVasa.",
                    extra_tags="auth-toast",
                )
                return redirect("profile_setup")
    else:
        form = SignupForm()
    return render(request, "marketplace/signup.html", {"form": form, "next": next_url})


def logout_view(request):
    if request.method != "POST":
        raise Http404
    logout(request)
    messages.info(request, "You have been signed out.", extra_tags="auth-toast")
    return redirect("home")


def service_worker(request):
    response = FileResponse(
        (settings.BASE_DIR / "static" / "service-worker.js").open("rb"),
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


