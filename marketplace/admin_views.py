import re
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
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
    SellerProfile,
    log_admin_action,
)


def staff_required(view_func):
    """Ensure user is logged in as staff, redirecting to default user login URL if not."""
    return staff_member_required(view_func, login_url="login")


@staff_required
def moderation_queue_view(request):
    """OLX-style Moderation Queue for flagged and reported listings with proof and 1-click actions."""
    assigned_city = get_moderator_city(request.user)

    # Base queryset: listings flagged or having pending reports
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

    # Filter tab: all, flagged_only, reported_only
    filter_type = request.GET.get("filter", "all")
    if filter_type == "flagged":
        listings = listings.filter(flagged_for_review=True)
    elif filter_type == "reported":
        listings = listings.filter(reports__review_status=MarketplaceReport.ReviewStatus.PENDING).distinct()

    city_id = request.GET.get("city")
    if city_id and not assigned_city:
        listings = listings.filter(city_id=city_id)

    paginator = Paginator(listings, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    cities = City.objects.filter(is_active=True)

    context = {
        "title": "Listing Moderation Queue",
        "page_obj": page_obj,
        "filter_type": filter_type,
        "selected_city_id": city_id,
        "cities": cities,
        "assigned_city": assigned_city,
        "total_queue_count": listings.count(),
        "total_count": listings.count(),
        "has_permission": True,
        "site_header": "GreenVasa Back-Office",
    }
    return render(request, "dashboard/moderation.html", context)


@staff_required
@require_POST
def moderation_action_view(request, listing_id, action):
    """Execute one-click moderation action: approve, hide, delete."""
    assigned_city = get_moderator_city(request.user)
    listing = get_object_or_404(Listing.objects.select_related("city"), pk=listing_id)

    if assigned_city and listing.city_id != assigned_city.pk:
        return HttpResponseForbidden("You are not authorized to moderate listings outside your assigned city.")

    title = listing.title
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "admin_moderation_queue"

    if action == "approve":
        moderation_approve_listing(listing, request.user, request=request)
        messages.success(request, f"✓ Approved: Listing #{listing_id} ('{title}') is now active and clear.")
    elif action == "hide":
        moderation_hide_listing(listing, request.user, request=request)
        messages.warning(request, f"Listing #{listing_id} ('{title}') was hidden from public marketplace.")
    elif action == "delete":
        moderation_delete_listing(listing, request.user, request=request)
        messages.error(request, f"Listing #{listing_id} ('{title}') was permanently deleted.")
    else:
        raise Http404("Unknown action.")

    return redirect(next_url)


@staff_required
def reports_queue_view(request):
    """OLX-style Reports Queue: view complaints, attached proof, reporter notes, and 1-click actions."""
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

    report_type_filter = request.GET.get("type", "")
    if report_type_filter in MarketplaceReport.ReportType.values:
        reports = reports.filter(report_type=report_type_filter)

    paginator = Paginator(reports, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Quick metrics for badges
    pending_count = MarketplaceReport.objects.filter(review_status=MarketplaceReport.ReviewStatus.PENDING)
    if assigned_city:
        pending_count = pending_count.filter(
            Q(listing__city=assigned_city) | Q(target_user__seller_profile__city=assigned_city)
        )

    context = {
        "title": "Reports & Complaints Queue",
        "page_obj": page_obj,
        "status_filter": status_filter,
        "report_type_filter": report_type_filter,
        "pending_count": pending_count.count(),
        "assigned_city": assigned_city,
        "has_permission": True,
        "site_header": "GreenVasa Back-Office",
        "report_types": MarketplaceReport.ReportType.choices,
    }
    return render(request, "dashboard/reports.html", context)


@staff_required
@require_POST
def report_action_view(request, report_id, action):
    """Execute one-click action from Reports Queue: dismiss, warn, hide_listing, block_user, unblock_user."""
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

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "admin_reports_queue"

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
            f"User {target_desc} blocked: Phone banned, active listings hidden, and user account deactivated.",
        )
    elif action == "unblock-user":
        ok, target_desc = report_unblock_user(report, request.user, request=request)
        messages.success(request, f"User {target_desc} unblocked: Phone ban lifted and account reactivated.")
    else:
        raise Http404("Unknown report action.")

    return redirect(next_url)


@staff_required
@require_POST
def user_management_action_view(request, profile_id, action):
    """Execute one-click action for a seller profile: warn, block, unblock."""
    profile = get_object_or_404(SellerProfile.objects.select_related("user", "city"), pk=profile_id)
    assigned_city = get_moderator_city(request.user)

    if assigned_city and profile.city_id != assigned_city.pk:
        return HttpResponseForbidden("You are not authorized to manage users outside your assigned city.")

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/adminpanel/marketplace/sellerprofile/"

    if action == "warn":
        count = user_warn(profile, request.user, request=request)
        messages.warning(request, f"Warned {profile.contact_label}. Warning count is now {count}.")
    elif action == "block":
        hidden = user_block(profile, request.user, request=request)
        messages.error(
            request,
            f"Blocked {profile.contact_label}: Phone/email banned, {hidden} active listing(s) hidden, and login deactivated.",
        )
    elif action == "unblock":
        user_unblock(profile, request.user, request=request)
        messages.success(request, f"Unblocked {profile.contact_label}: Phone/email ban lifted and account restored.")
    else:
        raise Http404("Unknown user action.")

    return redirect(next_url)


@staff_required
def bulk_add_areas_view(request):
    """Bulk-add areas to a city without developer intervention."""
    cities = City.objects.filter(is_active=True)
    assigned_city = get_moderator_city(request.user)
    if assigned_city:
        cities = cities.filter(pk=assigned_city.pk)

    if request.method == "POST":
        city_id = request.POST.get("city_id")
        areas_text = request.POST.get("areas_text", "")
        city = get_object_or_404(City, pk=city_id)

        if assigned_city and city.pk != assigned_city.pk:
            return HttpResponseForbidden("Unauthorized city.")

        # Split on newlines, commas, or semicolons
        names = [n.strip() for n in re.split(r"[\n,;]+", areas_text) if n.strip()]
        created_count = 0
        existing_count = 0

        for name in names:
            area, created = Area.objects.get_or_create(city=city, name=name)
            if created:
                created_count += 1
            else:
                existing_count += 1

        log_admin_action(
            request,
            AdminActionLog.Action.CREATE_RECORD,
            target_model="Area",
            target_repr=f"{city.name} ({created_count} areas)",
            details=f"Bulk-added {created_count} areas to {city.name}. {existing_count} were already present.",
        )

        messages.success(
            request,
            f"Added {created_count} area(s) to {city.name}. ({existing_count} already existed)",
        )
        return redirect("/administration/dashboard/catalog/")

    return redirect("/administration/dashboard/catalog/")


@staff_required
def bulk_add_banned_words_view(request):
    """Bulk-add banned words / flagged terms without developer intervention."""
    if request.method == "POST":
        words_text = request.POST.get("words_text", "")
        # Split on commas, newlines, semicolons
        terms = [t.strip().lower() for t in re.split(r"[\n,;]+", words_text) if t.strip()]
        created_count = 0
        existing_count = 0

        for term in terms:
            obj, created = ListingFlagTerm.objects.get_or_create(term=term)
            if created:
                created_count += 1
            else:
                existing_count += 1

        log_admin_action(
            request,
            AdminActionLog.Action.CREATE_RECORD,
            target_model="ListingFlagTerm",
            target_repr=f"{created_count} terms",
            details=f"Bulk-added {created_count} banned words. {existing_count} already existed.",
        )

        messages.success(
            request,
            f"Added {created_count} banned word(s). ({existing_count} already existed)",
        )
        return redirect("/administration/dashboard/banned-words/")

    return redirect("/administration/dashboard/banned-words/")
