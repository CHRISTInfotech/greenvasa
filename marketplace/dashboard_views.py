import re
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .admin_services import (
    get_moderator_city,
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
from .models import (
    AdminActionLog,
    Area,
    Category,
    City,
    Listing,
    ListingFlagTerm,
    MarketplaceReport,
    MarketplaceSetting,
    ModeratorProfile,
    SellerProfile,
    get_marketplace_settings,
    log_admin_action,
)

User = get_user_model()


def staff_required(view_func):
    """Ensure user is logged in as staff, redirecting to default user login URL if not."""
    return staff_member_required(view_func, login_url="login")


def _require_superuser(view_func):
    """Decorator to restrict view to superusers."""
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            return HttpResponseForbidden("This section requires superadmin privileges.")
        return view_func(request, *args, **kwargs)
    return wrapper


@staff_required
def dashboard_index(request):
    """KPI Metrics Overview Dashboard with live queue snapshots."""
    assigned_city = get_moderator_city(request.user)

    # Base querysets
    listings = Listing.objects.all()
    reports = MarketplaceReport.objects.all()
    sellers = SellerProfile.objects.all()

    if assigned_city:
        listings = listings.filter(city=assigned_city)
        reports = reports.filter(
            Q(listing__city=assigned_city) | Q(target_user__seller_profile__city=assigned_city)
        )
        sellers = sellers.filter(city=assigned_city)

    # KPI counts
    total_users = sellers.count()
    total_listings = listings.filter(status=Listing.Status.ACTIVE).count()
    sold_items = listings.filter(status=Listing.Status.SOLD).count()
    open_reports = reports.filter(review_status=MarketplaceReport.ReviewStatus.PENDING).count()
    flagged_listings = listings.filter(flagged_for_review=True).count()

    # Recent flagged / reported listings
    recent_flagged = (
        listings.filter(
            Q(flagged_for_review=True) | Q(reports__review_status=MarketplaceReport.ReviewStatus.PENDING)
        )
        .distinct()
        .select_related("city", "category", "seller")
        .prefetch_related("images")
        .order_by("-updated_at")[:6]
    )

    # Recent open reports
    recent_reports = (
        reports.filter(review_status=MarketplaceReport.ReviewStatus.PENDING)
        .select_related("reporter", "target_user", "listing", "listing__city")
        .prefetch_related("listing__images")
        .order_by("-created_at")[:6]
    )

    # Recent admin activity logs
    recent_logs = AdminActionLog.objects.select_related("admin_user").order_by("-created_at")[:8]

    context = {
        "title": "Admin Dashboard",
        "active_tab": "overview",
        "assigned_city": assigned_city,
        "kpis": {
            "total_users": total_users,
            "total_listings": total_listings,
            "sold_items": sold_items,
            "open_reports": open_reports,
            "flagged_listings": flagged_listings,
        },
        "recent_flagged": recent_flagged,
        "recent_reports": recent_reports,
        "recent_logs": recent_logs,
    }
    return render(request, "dashboard/index.html", context)


@staff_required
def dashboard_moderation(request):
    """OLX-style Moderation Queue: flagged keywords, reported items, proof images, and 1-click actions."""
    assigned_city = get_moderator_city(request.user)

    listings = (
        Listing.objects.filter(
            Q(flagged_for_review=True) | Q(reports__review_status=MarketplaceReport.ReviewStatus.PENDING)
        )
        .distinct()
        .select_related("city", "category", "seller", "seller__user")
        .prefetch_related("images", "reports")
        .order_by("-updated_at")
    )

    if assigned_city:
        listings = listings.filter(city=assigned_city)

    filter_type = request.GET.get("filter", "all")
    if filter_type == "flagged":
        listings = listings.filter(flagged_for_review=True)
    elif filter_type == "reported":
        listings = listings.filter(reports__review_status=MarketplaceReport.ReviewStatus.PENDING).distinct()

    city_id = request.GET.get("city")
    if city_id and not assigned_city:
        listings = listings.filter(city_id=city_id)

    q = request.GET.get("q", "").strip()
    if q:
        listings = listings.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(seller__phone__icontains=q)
            | Q(seller__name__icontains=q)
        )

    paginator = Paginator(listings, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    cities = City.objects.filter(is_active=True)

    context = {
        "title": "Listing Moderation Queue",
        "active_tab": "moderation",
        "page_obj": page_obj,
        "filter_type": filter_type,
        "selected_city_id": city_id,
        "search_query": q,
        "cities": cities,
        "assigned_city": assigned_city,
        "total_count": paginator.count,
    }
    return render(request, "dashboard/moderation.html", context)


@staff_required
@require_POST
def dashboard_moderation_action(request, listing_id, action):
    """Execute one-click moderation action on listing: approve, hide, delete, block-seller."""
    assigned_city = get_moderator_city(request.user)
    listing = get_object_or_404(Listing.objects.select_related("city", "seller", "seller__user"), pk=listing_id)

    if assigned_city and listing.city_id != assigned_city.pk:
        return HttpResponseForbidden("You are not authorized to moderate listings outside your assigned city.")

    title = listing.title
    next_url = request.POST.get("next") or "/administration/dashboard/moderation/"

    if action == "approve":
        moderation_approve_listing(listing, request.user, request=request)
        messages.success(request, f"✓ Approved: Listing #{listing_id} ('{title}') is now active.")
    elif action == "hide":
        moderation_hide_listing(listing, request.user, request=request)
        messages.warning(request, f"Listing #{listing_id} ('{title}') was hidden from public marketplace.")
    elif action == "delete":
        moderation_delete_listing(listing, request.user, request=request)
        messages.error(request, f"Listing #{listing_id} ('{title}') was permanently deleted.")
    elif action == "block-seller":
        seller = listing.seller
        hidden = user_block(seller, request.user, request=request, reason=f"Blocked via flagged listing #{listing_id}")
        messages.error(
            request,
            f"Blocked seller {seller.contact_label}: Phone/email banned, {hidden} active listing(s) hidden, user deactivated.",
        )
    else:
        raise Http404("Unknown action.")

    return redirect(next_url)


@staff_required
def dashboard_reports(request):
    """OLX-style Reports Queue: view complaints, attached proof screenshots, and 1-click actions."""
    assigned_city = get_moderator_city(request.user)

    reports = (
        MarketplaceReport.objects.select_related(
            "reporter", "target_user", "target_user__seller_profile", "listing", "listing__city", "listing__seller"
        )
        .prefetch_related("listing__images")
        .order_by("review_status", "-created_at")
    )

    if assigned_city:
        reports = reports.filter(
            Q(listing__city=assigned_city) | Q(target_user__seller_profile__city=assigned_city)
        )

    status_filter = request.GET.get("status", "pending")
    if status_filter in MarketplaceReport.ReviewStatus.values:
        reports = reports.filter(review_status=status_filter)
    elif status_filter == "all":
        pass  # Show all

    report_type_filter = request.GET.get("type", "")
    if report_type_filter in MarketplaceReport.ReportType.values:
        reports = reports.filter(report_type=report_type_filter)

    q = request.GET.get("q", "").strip()
    if q:
        reports = reports.filter(
            Q(description__icontains=q)
            | Q(target_phone__icontains=q)
            | Q(target_user__username__icontains=q)
            | Q(reporter__username__icontains=q)
        )

    paginator = Paginator(reports, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Count pending
    pending_count = MarketplaceReport.objects.filter(review_status=MarketplaceReport.ReviewStatus.PENDING)
    if assigned_city:
        pending_count = pending_count.filter(
            Q(listing__city=assigned_city) | Q(target_user__seller_profile__city=assigned_city)
        )

    context = {
        "title": "Reports & Complaints Queue",
        "active_tab": "reports",
        "page_obj": page_obj,
        "status_filter": status_filter,
        "report_type_filter": report_type_filter,
        "search_query": q,
        "pending_count": pending_count.count(),
        "assigned_city": assigned_city,
        "report_types": MarketplaceReport.ReportType.choices,
    }
    return render(request, "dashboard/reports.html", context)


@staff_required
@require_POST
def dashboard_report_action(request, report_id, action):
    """Execute one-click action from Reports Queue: dismiss, warn, hide-listing, block-user, unblock-user."""
    assigned_city = get_moderator_city(request.user)
    report = get_object_or_404(
        MarketplaceReport.objects.select_related("listing", "target_user", "target_user__seller_profile"),
        pk=report_id,
    )

    if assigned_city:
        report_city = None
        if report.listing and report.listing.city_id:
            report_city = report.listing.city_id
        elif report.target_user and hasattr(report.target_user, "seller_profile"):
            report_city = report.target_user.seller_profile.city_id
        if report_city and report_city != assigned_city.pk:
            return HttpResponseForbidden("You are not authorized to act on reports outside your assigned city.")

    next_url = request.POST.get("next") or "/administration/dashboard/reports/"

    if action == "dismiss":
        report_dismiss(report, request.user, request=request)
        messages.info(request, f"Report #{report.pk} was dismissed.")
    elif action == "warn":
        ok, warning_count = report_warn_user(report, request.user, request=request)
        messages.warning(request, f"Target user warned. Total warning count is now {warning_count}.")
    elif action == "hide-listing":
        ok, title_or_msg = report_hide_listing(report, request.user, request=request)
        if ok:
            messages.warning(request, f"Listing '{title_or_msg}' attached to report #{report.pk} was hidden.")
        else:
            messages.error(request, title_or_msg)
    elif action == "block-user":
        ok, target_desc = report_block_user(report, request.user, request=request)
        messages.error(
            request,
            f"User {target_desc} blocked: Phone banned, active listings hidden, and user deactivated.",
        )
    elif action == "unblock-user":
        ok, target_desc = report_unblock_user(report, request.user, request=request)
        messages.success(request, f"User {target_desc} unblocked: Phone ban lifted and account reactivated.")
    else:
        raise Http404("Unknown report action.")

    return redirect(next_url)


@staff_required
def dashboard_users(request):
    """User Management: search, warn, block, unblock, clear safety hold, toggle verified resident."""
    assigned_city = get_moderator_city(request.user)

    profiles = (
        SellerProfile.objects.select_related("user", "city")
        .prefetch_related("listings")
        .order_by("-created_at")
    )

    if assigned_city:
        profiles = profiles.filter(city=assigned_city)

    # Filter status: all, active, blocked, hold, warned
    status_filter = request.GET.get("status", "all")
    if status_filter == "blocked":
        profiles = profiles.filter(blocked=True)
    elif status_filter == "hold":
        profiles = profiles.filter(safety_hold=True)
    elif status_filter == "warned":
        profiles = profiles.filter(warning_count__gt=0)
    elif status_filter == "active":
        profiles = profiles.filter(blocked=False, safety_hold=False)

    city_id = request.GET.get("city")
    if city_id and not assigned_city:
        profiles = profiles.filter(city_id=city_id)

    q = request.GET.get("q", "").strip()
    if q:
        profiles = profiles.filter(
            Q(phone__icontains=q)
            | Q(name__icontains=q)
            | Q(area__icontains=q)
            | Q(user__username__icontains=q)
            | Q(user__email__icontains=q)
            | Q(moderation_notes__icontains=q)
        )

    paginator = Paginator(profiles, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    cities = City.objects.filter(is_active=True)

    context = {
        "title": "User Management",
        "active_tab": "users",
        "page_obj": page_obj,
        "status_filter": status_filter,
        "selected_city_id": city_id,
        "search_query": q,
        "cities": cities,
        "assigned_city": assigned_city,
        "total_count": paginator.count,
    }
    return render(request, "dashboard/users.html", context)


@staff_required
@require_POST
def dashboard_user_action(request, profile_id, action):
    """Execute one-click user action: warn, block, unblock, clear-hold, verify-resident, unverify-resident."""
    profile = get_object_or_404(SellerProfile.objects.select_related("user", "city"), pk=profile_id)
    assigned_city = get_moderator_city(request.user)

    if assigned_city and profile.city_id != assigned_city.pk:
        return HttpResponseForbidden("You are not authorized to manage users outside your assigned city.")

    next_url = request.POST.get("next") or "/administration/dashboard/users/"
    reason = request.POST.get("reason", "").strip()

    if action == "warn":
        count = user_warn(profile, request.user, request=request, reason=reason)
        messages.warning(request, f"Warned {profile.contact_label}. Total warnings: {count}.")
    elif action == "block":
        hidden = user_block(profile, request.user, request=request, reason=reason)
        messages.error(
            request,
            f"Blocked {profile.contact_label}: Phone/email banned, {hidden} active listing(s) hidden, user deactivated.",
        )
    elif action == "unblock":
        user_unblock(profile, request.user, request=request)
        messages.success(request, f"Unblocked {profile.contact_label}: Ban lifted and account reactivated.")
    elif action == "clear-hold":
        profile.safety_hold = False
        profile.save(update_fields=["safety_hold"])
        log_admin_action(
            request,
            AdminActionLog.Action.UPDATE_RECORD,
            target_model="SellerProfile",
            target_id=profile.pk,
            target_repr=profile.contact_label,
            details=f"Cleared safety hold on {profile.contact_label}.",
        )
        messages.success(request, f"Cleared safety hold on {profile.contact_label}.")
    elif action == "verify-resident":
        profile.verified_resident = True
        profile.save(update_fields=["verified_resident"])
        log_admin_action(
            request,
            AdminActionLog.Action.UPDATE_RECORD,
            target_model="SellerProfile",
            target_id=profile.pk,
            target_repr=profile.contact_label,
            details=f"Marked {profile.contact_label} as verified resident.",
        )
        messages.success(request, f"Marked {profile.contact_label} as a verified resident.")
    elif action == "unverify-resident":
        profile.verified_resident = False
        profile.save(update_fields=["verified_resident"])
        log_admin_action(
            request,
            AdminActionLog.Action.UPDATE_RECORD,
            target_model="SellerProfile",
            target_id=profile.pk,
            target_repr=profile.contact_label,
            details=f"Removed verified resident status from {profile.contact_label}.",
        )
        messages.info(request, f"Removed verified resident status from {profile.contact_label}.")
    else:
        raise Http404("Unknown user action.")

    return redirect(next_url)


@staff_required
def dashboard_catalog(request):
    """Manage Categories, Cities, and Areas without a developer."""
    assigned_city = get_moderator_city(request.user)

    cities = City.objects.all().order_by("name")
    if assigned_city:
        areas = Area.objects.filter(city=assigned_city).select_related("city").order_by("name")
    else:
        selected_city_id = request.GET.get("city_id")
        if selected_city_id:
            areas = Area.objects.filter(city_id=selected_city_id).select_related("city").order_by("name")
        else:
            areas = Area.objects.all().select_related("city").order_by("city__name", "name")

    categories = (
        Category.objects.annotate(listing_count=Count("listings"))
        .order_by("name")
    )

    context = {
        "title": "Catalog Management",
        "active_tab": "catalog",
        "categories": categories,
        "cities": cities,
        "areas": areas,
        "assigned_city": assigned_city,
        "selected_city_id": request.GET.get("city_id", ""),
    }
    return render(request, "dashboard/catalog.html", context)


@staff_required
@require_POST
def dashboard_catalog_action(request, entity, action):
    """Handle Catalog actions: add/toggle/delete category, city, area, or bulk-add areas."""
    assigned_city = get_moderator_city(request.user)
    next_url = request.POST.get("next") or "/administration/dashboard/catalog/"

    if entity == "category":
        if not request.user.is_superuser:
            return HttpResponseForbidden("Category management requires superadmin.")
        if action == "add":
            name = request.POST.get("name", "").strip()
            slug = request.POST.get("slug", "").strip() or slugify(name)
            icon = request.POST.get("icon", "🛍️").strip() or "🛍️"
            if name:
                cat, created = Category.objects.get_or_create(name=name, defaults={"slug": slug, "icon": icon})
                if created:
                    log_admin_action(request, AdminActionLog.Action.CREATE_RECORD, "Category", cat.pk, cat.name, f"Created category '{cat.name}'")
                    messages.success(request, f"Created category '{cat.name}'.")
                else:
                    messages.warning(request, f"Category '{name}' already exists.")
        elif action == "toggle":
            cat_id = request.POST.get("category_id")
            cat = get_object_or_404(Category, pk=cat_id)
            cat.is_active = not cat.is_active
            cat.save(update_fields=["is_active"])
            log_admin_action(request, AdminActionLog.Action.UPDATE_RECORD, "Category", cat.pk, cat.name, f"Toggled is_active to {cat.is_active}")
            messages.info(request, f"Category '{cat.name}' is now {'active' if cat.is_active else 'inactive'}.")
        elif action == "delete":
            cat_id = request.POST.get("category_id")
            cat = get_object_or_404(Category, pk=cat_id)
            name = cat.name
            if cat.listings.exists():
                messages.error(request, f"Cannot delete '{name}': active listings exist in this category. Disable it instead.")
            else:
                cat.delete()
                log_admin_action(request, AdminActionLog.Action.DELETE_RECORD, "Category", cat_id, name, f"Deleted category '{name}'")
                messages.success(request, f"Deleted category '{name}'.")

    elif entity == "city":
        if not request.user.is_superuser:
            return HttpResponseForbidden("City management requires superadmin.")
        if action == "add":
            name = request.POST.get("name", "").strip()
            slug = request.POST.get("slug", "").strip() or slugify(name)
            if name:
                c, created = City.objects.get_or_create(name=name, defaults={"slug": slug, "is_active": True})
                if created:
                    log_admin_action(request, AdminActionLog.Action.CREATE_RECORD, "City", c.pk, c.name, f"Created city '{c.name}'")
                    messages.success(request, f"Created city '{c.name}'.")
                else:
                    messages.warning(request, f"City '{name}' already exists.")
        elif action == "toggle":
            city_id = request.POST.get("city_id")
            c = get_object_or_404(City, pk=city_id)
            c.is_active = not c.is_active
            c.save(update_fields=["is_active"])
            log_admin_action(request, AdminActionLog.Action.UPDATE_RECORD, "City", c.pk, c.name, f"Toggled is_active to {c.is_active}")
            messages.info(request, f"City '{c.name}' is now {'active' if c.is_active else 'inactive'}.")
        elif action == "delete":
            city_id = request.POST.get("city_id")
            c = get_object_or_404(City, pk=city_id)
            name = c.name
            if c.listings.exists() or c.residents.exists():
                messages.error(request, f"Cannot delete '{name}': listings or residents are associated. Deactivate it instead.")
            else:
                c.delete()
                log_admin_action(request, AdminActionLog.Action.DELETE_RECORD, "City", city_id, name, f"Deleted city '{name}'")
                messages.success(request, f"Deleted city '{name}'.")

    elif entity == "area":
        if action == "add":
            city_id = request.POST.get("city_id")
            name = request.POST.get("name", "").strip()
            c = get_object_or_404(City, pk=city_id)
            if assigned_city and c.pk != assigned_city.pk:
                return HttpResponseForbidden("Unauthorized city.")
            if name:
                area, created = Area.objects.get_or_create(city=c, name=name)
                if created:
                    log_admin_action(request, AdminActionLog.Action.CREATE_RECORD, "Area", area.pk, f"{area.name} ({c.name})", f"Created area '{area.name}' in {c.name}")
                    messages.success(request, f"Created area '{area.name}' in {c.name}.")
                else:
                    messages.warning(request, f"Area '{name}' already exists in {c.name}.")
        elif action == "delete":
            area_id = request.POST.get("area_id")
            area = get_object_or_404(Area.objects.select_related("city"), pk=area_id)
            if assigned_city and area.city_id != assigned_city.pk:
                return HttpResponseForbidden("Unauthorized city.")
            name = area.name
            city_name = area.city.name
            area.delete()
            log_admin_action(request, AdminActionLog.Action.DELETE_RECORD, "Area", area_id, f"{name} ({city_name})", f"Deleted area '{name}' from {city_name}")
            messages.success(request, f"Deleted area '{name}' from {city_name}.")
        elif action == "bulk-add":
            city_id = request.POST.get("city_id")
            areas_text = request.POST.get("areas_text", "")
            c = get_object_or_404(City, pk=city_id)
            if assigned_city and c.pk != assigned_city.pk:
                return HttpResponseForbidden("Unauthorized city.")
            names = [n.strip() for n in re.split(r"[\n,;]+", areas_text) if n.strip()]
            created_count = 0
            existing_count = 0
            for n in names:
                _, created = Area.objects.get_or_create(city=c, name=n)
                if created:
                    created_count += 1
                else:
                    existing_count += 1
            log_admin_action(
                request,
                AdminActionLog.Action.CREATE_RECORD,
                "Area",
                "",
                f"{c.name} ({created_count} areas)",
                f"Bulk-added {created_count} areas to {c.name}. {existing_count} already existed.",
            )
            messages.success(request, f"Added {created_count} area(s) to {c.name}. ({existing_count} already existed)")

    return redirect(next_url)


@staff_required
def dashboard_banned_words(request):
    """Manage Banned Words / Flagged Terms without a developer."""
    terms = ListingFlagTerm.objects.all().order_by("term")

    q = request.GET.get("q", "").strip()
    if q:
        terms = terms.filter(term__icontains=q)

    status = request.GET.get("status")
    if status == "active":
        terms = terms.filter(is_active=True)
    elif status == "inactive":
        terms = terms.filter(is_active=False)

    paginator = Paginator(terms, 30)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "title": "Banned Words & Flagged Terms",
        "active_tab": "banned_words",
        "page_obj": page_obj,
        "search_query": q,
        "status_filter": status or "all",
        "total_count": paginator.count,
    }
    return render(request, "dashboard/banned_words.html", context)


@staff_required
@require_POST
def dashboard_banned_words_action(request, action):
    """Handle Banned Words actions: add, bulk-add, toggle, delete."""
    next_url = request.POST.get("next") or "/administration/dashboard/banned-words/"

    if action == "add":
        term = request.POST.get("term", "").strip().lower()
        if term:
            obj, created = ListingFlagTerm.objects.get_or_create(term=term)
            if created:
                log_admin_action(request, AdminActionLog.Action.CREATE_RECORD, "ListingFlagTerm", obj.pk, term, f"Added banned word '{term}'")
                messages.success(request, f"Added banned word '{term}'.")
            else:
                messages.warning(request, f"Term '{term}' is already on the list.")
    elif action == "bulk-add":
        words_text = request.POST.get("words_text", "")
        terms = [t.strip().lower() for t in re.split(r"[\n,;]+", words_text) if t.strip()]
        created_count = 0
        existing_count = 0
        for t in terms:
            _, created = ListingFlagTerm.objects.get_or_create(term=t)
            if created:
                created_count += 1
            else:
                existing_count += 1
        log_admin_action(
            request,
            AdminActionLog.Action.CREATE_RECORD,
            "ListingFlagTerm",
            "",
            f"{created_count} terms",
            f"Bulk-added {created_count} banned words. {existing_count} already existed.",
        )
        messages.success(request, f"Added {created_count} banned word(s). ({existing_count} already existed)")
    elif action == "toggle":
        term_id = request.POST.get("term_id")
        obj = get_object_or_404(ListingFlagTerm, pk=term_id)
        obj.is_active = not obj.is_active
        obj.save(update_fields=["is_active"])
        log_admin_action(request, AdminActionLog.Action.UPDATE_RECORD, "ListingFlagTerm", obj.pk, obj.term, f"Toggled term is_active to {obj.is_active}")
        messages.info(request, f"Term '{obj.term}' is now {'active' if obj.is_active else 'inactive'}.")
    elif action == "delete":
        term_id = request.POST.get("term_id")
        obj = get_object_or_404(ListingFlagTerm, pk=term_id)
        term_text = obj.term
        obj.delete()
        log_admin_action(request, AdminActionLog.Action.DELETE_RECORD, "ListingFlagTerm", term_id, term_text, f"Deleted banned word '{term_text}'")
        messages.success(request, f"Deleted term '{term_text}'.")
    else:
        raise Http404("Unknown action.")

    return redirect(next_url)


@staff_required
@_require_superuser
def dashboard_settings(request):
    """Superadmin-only Platform Settings."""
    setting = get_marketplace_settings()

    if request.method == "POST":
        try:
            setting.new_seller_listing_limit = int(request.POST.get("new_seller_listing_limit", 3))
            setting.new_seller_window_days = int(request.POST.get("new_seller_window_days", 7))
            setting.seller_auto_hide_report_threshold = int(request.POST.get("seller_auto_hide_report_threshold", 3))
            setting.signup_limited_to_enabled_cities = request.POST.get("signup_limited_to_enabled_cities") == "on"
            setting.is_customized = True
            setting.updated_by = request.user
            setting.save()

            log_admin_action(
                request,
                AdminActionLog.Action.UPDATE_SETTINGS,
                target_model="MarketplaceSetting",
                target_id=setting.pk,
                target_repr="Platform Settings",
                details=(
                    f"Updated settings: limit={setting.new_seller_listing_limit}, "
                    f"window={setting.new_seller_window_days}d, threshold={setting.seller_auto_hide_report_threshold}, "
                    f"signup_limited={setting.signup_limited_to_enabled_cities}"
                ),
            )
            messages.success(request, "✓ Platform settings updated successfully.")
        except Exception as e:
            messages.error(request, f"Failed to update settings: {e}")
        return redirect("/administration/dashboard/settings/")

    context = {
        "title": "Platform Settings",
        "active_tab": "settings",
        "setting": setting,
    }
    return render(request, "dashboard/settings.html", context)


@staff_required
@_require_superuser
def dashboard_moderators(request):
    """Superadmin-only Moderator Management: assign city scopes, promote moderators."""
    staff_users = User.objects.filter(is_staff=True).select_related("moderator_profile", "moderator_profile__assigned_city").order_by("username")
    cities = City.objects.filter(is_active=True).order_by("name")

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "assign_city":
            user_id = request.POST.get("user_id")
            city_id = request.POST.get("city_id")
            notes = request.POST.get("notes", "").strip()

            target_user = get_object_or_404(User, pk=user_id)
            city = get_object_or_404(City, pk=city_id) if city_id else None

            mod_profile, created = ModeratorProfile.objects.get_or_create(user=target_user)
            mod_profile.assigned_city = city
            mod_profile.notes = notes
            mod_profile.save()

            city_name = city.name if city else "All cities (unrestricted)"
            log_admin_action(
                request,
                AdminActionLog.Action.UPDATE_RECORD,
                "ModeratorProfile",
                mod_profile.pk,
                target_user.username,
                f"Assigned moderator {target_user.username} to {city_name}",
            )
            messages.success(request, f"Updated moderator {target_user.username}: assigned to {city_name}.")
        elif action == "add_moderator":
            username_or_email = request.POST.get("identifier", "").strip()
            city_id = request.POST.get("city_id")
            user = User.objects.filter(Q(username__iexact=username_or_email) | Q(email__iexact=username_or_email)).first()
            if not user:
                messages.error(request, f"User '{username_or_email}' not found.")
            else:
                user.is_staff = True
                user.save(update_fields=["is_staff"])
                city = get_object_or_404(City, pk=city_id) if city_id else None
                mod_profile, _ = ModeratorProfile.objects.get_or_create(user=user)
                mod_profile.assigned_city = city
                mod_profile.save()
                messages.success(request, f"Promoted {user.username} to staff moderator.")
        return redirect("/administration/dashboard/moderators/")

    context = {
        "title": "Moderator Management",
        "active_tab": "moderators",
        "staff_users": staff_users,
        "cities": cities,
    }
    return render(request, "dashboard/moderators.html", context)


@staff_required
def dashboard_audit_logs(request):
    """Searchable, filterable audit trail of all staff and moderation actions."""
    logs = AdminActionLog.objects.select_related("admin_user").order_by("-created_at")

    action_filter = request.GET.get("action", "")
    if action_filter in AdminActionLog.Action.values:
        logs = logs.filter(action=action_filter)

    admin_id = request.GET.get("admin_id")
    if admin_id:
        logs = logs.filter(admin_user_id=admin_id)

    q = request.GET.get("q", "").strip()
    if q:
        logs = logs.filter(
            Q(target_repr__icontains=q)
            | Q(details__icontains=q)
            | Q(target_model__icontains=q)
            | Q(admin_user__username__icontains=q)
            | Q(ip_address__icontains=q)
        )

    paginator = Paginator(logs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    staff_users = User.objects.filter(is_staff=True).order_by("username")

    context = {
        "title": "Audit Logs",
        "active_tab": "audit_logs",
        "page_obj": page_obj,
        "action_filter": action_filter,
        "selected_admin_id": admin_id,
        "search_query": q,
        "actions": AdminActionLog.Action.choices,
        "staff_users": staff_users,
        "total_count": paginator.count,
    }
    return render(request, "dashboard/audit_logs.html", context)
