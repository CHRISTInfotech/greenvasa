from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from .models import (
    AdminActionLog,
    BlockedEmail,
    BlockedPhone,
    Listing,
    MarketplaceReport,
    SellerProfile,
    log_admin_action,
)


def delete_user_sessions(user):
    """Delete every unexpired database-backed session belonging to a user."""
    if user is None:
        return 0

    from django.contrib.sessions.models import Session

    matching_keys = []
    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator(chunk_size=500):
        if session.get_decoded().get("_auth_user_id") == str(user.pk):
            matching_keys.append(session.session_key)

    if not matching_keys:
        return 0
    deleted, _ = Session.objects.filter(session_key__in=matching_keys).delete()
    return deleted


def _ban_contacts(phone, user, reason):
    if phone:
        BlockedPhone.objects.get_or_create(phone=phone, defaults={"reason": reason})
    if user and user.email:
        BlockedEmail.objects.get_or_create(email=user.email.lower(), defaults={"reason": reason})


def _unban_contacts(phone, user):
    if phone:
        BlockedPhone.objects.filter(phone=phone).delete()
    if user and user.email:
        BlockedEmail.objects.filter(email__iexact=user.email).delete()


def get_moderator_city(user):
    """Return the assigned City for a moderator, or None if superadmin / unconstrained."""
    if not user or not user.is_authenticated or user.is_superuser:
        return None
    try:
        mod_profile = getattr(user, "moderator_profile", None)
        return mod_profile.assigned_city if mod_profile else None
    except Exception:
        return None


def moderation_approve_listing(listing, admin_user, request=None):
    """Approve a flagged or reported listing: clear flags, mark active, resolve reports."""
    listing.flagged_for_review = False
    listing.review_flag_terms = ""
    if listing.status == Listing.Status.HIDDEN:
        listing.status = Listing.Status.ACTIVE
    listing.save(update_fields=["flagged_for_review", "review_flag_terms", "status", "updated_at"])

    # Resolve any pending reports on this listing
    pending_reports = listing.reports.filter(review_status=MarketplaceReport.ReviewStatus.PENDING)
    resolved_count = pending_reports.count()
    if resolved_count > 0:
        pending_reports.update(review_status=MarketplaceReport.ReviewStatus.REVIEWED)

    log_admin_action(
        request,
        AdminActionLog.Action.APPROVE_LISTING,
        target_model="Listing",
        target_id=listing.pk,
        target_repr=listing.title,
        details=f"Approved listing #{listing.pk}. Flag cleared; status set to active; {resolved_count} report(s) marked reviewed.",
    )
    return True


def moderation_hide_listing(listing, admin_user, request=None):
    """Hide a listing from marketplace search/browse."""
    listing.status = Listing.Status.HIDDEN
    listing.save(update_fields=["status", "updated_at"])

    # Mark associated pending reports as reviewed
    pending_reports = listing.reports.filter(review_status=MarketplaceReport.ReviewStatus.PENDING)
    resolved_count = pending_reports.count()
    if resolved_count > 0:
        pending_reports.update(review_status=MarketplaceReport.ReviewStatus.REVIEWED)

    log_admin_action(
        request,
        AdminActionLog.Action.HIDE_LISTING,
        target_model="Listing",
        target_id=listing.pk,
        target_repr=listing.title,
        details=f"Listing #{listing.pk} hidden by admin; {resolved_count} report(s) marked reviewed.",
    )
    return True


def moderation_delete_listing(listing, admin_user, request=None):
    """Permanently delete a listing."""
    listing_id = listing.pk
    listing_title = listing.title
    listing.delete()

    log_admin_action(
        request,
        AdminActionLog.Action.DELETE_LISTING,
        target_model="Listing",
        target_id=listing_id,
        target_repr=listing_title,
        details=f"Permanently deleted listing #{listing_id} ({listing_title}).",
    )
    return True


def report_dismiss(report, admin_user, request=None):
    """Dismiss a report as unfounded or resolved without action."""
    report.review_status = MarketplaceReport.ReviewStatus.DISMISSED
    report.save(update_fields=["review_status"])

    log_admin_action(
        request,
        AdminActionLog.Action.DISMISS_REPORT,
        target_model="MarketplaceReport",
        target_id=report.pk,
        target_repr=str(report),
        details=f"Dismissed report #{report.pk} submitted by {report.reporter.username} for reason '{report.get_reason_display()}'.",
    )
    return True


def _resolve_report_target_seller(report):
    """Resolve target SellerProfile and phone from a report."""
    seller = None
    phone = ""
    user = None

    if report.target_user:
        user = report.target_user
        seller = SellerProfile.objects.filter(user=report.target_user).first()
        phone = (seller.phone if seller else report.target_phone) or ""
    elif report.listing and report.listing.seller:
        seller = report.listing.seller
        user = seller.user
        phone = seller.phone or ""
    elif report.target_phone:
        phone = report.target_phone
        seller = SellerProfile.objects.filter(phone=report.target_phone).first()
        if seller:
            user = seller.user

    return seller, phone, user


def report_warn_user(report, admin_user, request=None):
    """Issue a formal warning to the reported target user and mark report reviewed."""
    seller, phone, user = _resolve_report_target_seller(report)

    if seller:
        seller.warning_count += 1
        seller.last_warned_at = timezone.now()
        timestamp = timezone.now().strftime("%Y-%m-%d %H:%M")
        note = f"[{timestamp}] Warned by {admin_user.username} re: report #{report.pk} ({report.get_reason_display()})"
        seller.moderation_notes = f"{seller.moderation_notes}\n{note}".strip()
        seller.save(update_fields=["warning_count", "last_warned_at", "moderation_notes"])
        warning_num = seller.warning_count
    else:
        warning_num = 1

    report.review_status = MarketplaceReport.ReviewStatus.REVIEWED
    report.save(update_fields=["review_status"])

    target_desc = phone or (user.username if user else "Unknown target")
    log_admin_action(
        request,
        AdminActionLog.Action.WARN_USER,
        target_model="SellerProfile",
        target_id=seller.pk if seller else "",
        target_repr=target_desc,
        details=f"Issued warning to user {target_desc} via report #{report.pk}. Total warnings: {warning_num}.",
    )
    return True, warning_num


def report_hide_listing(report, admin_user, request=None):
    """Hide the listing attached to a report."""
    if not report.listing:
        return False, "This report has no associated listing."

    listing = report.listing
    listing.status = Listing.Status.HIDDEN
    listing.save(update_fields=["status", "updated_at"])

    report.review_status = MarketplaceReport.ReviewStatus.REVIEWED
    report.save(update_fields=["review_status"])

    log_admin_action(
        request,
        AdminActionLog.Action.HIDE_LISTING,
        target_model="Listing",
        target_id=listing.pk,
        target_repr=listing.title,
        details=f"Hid listing #{listing.pk} ('{listing.title}') via report #{report.pk}.",
    )
    return True, listing.title


def report_block_user(report, admin_user, request=None):
    """Block user: removes listings, bans phone number, deactivates account."""
    seller, phone, user = _resolve_report_target_seller(report)

    if phone or user:
        _ban_contacts(phone, user, f"Banned by {admin_user.username} via report #{report.pk}")

    hidden_listings_count = 0
    if seller:
        seller.blocked = True
        seller.save(update_fields=["blocked"])
        hidden_listings_count = seller.listings.filter(status=Listing.Status.ACTIVE).update(
            status=Listing.Status.HIDDEN
        )

    if user:
        user.is_active = False
        user.save(update_fields=["is_active"])
        delete_user_sessions(user)

    report.review_status = MarketplaceReport.ReviewStatus.REVIEWED
    report.save(update_fields=["review_status"])

    target_desc = phone or (user.username if user else "Unknown")
    log_admin_action(
        request,
        AdminActionLog.Action.BLOCK_USER,
        target_model="SellerProfile",
        target_id=seller.pk if seller else "",
        target_repr=target_desc,
        details=f"Blocked user {target_desc}. Phone banned; {hidden_listings_count} active listing(s) hidden; user deactivated via report #{report.pk}.",
    )
    return True, target_desc


def report_unblock_user(report, admin_user, request=None):
    """Unblock user: removes phone ban, clears safety hold & blocked status, reactivates user."""
    seller, phone, user = _resolve_report_target_seller(report)

    _unban_contacts(phone, user)

    if seller:
        seller.blocked = False
        seller.safety_hold = False
        seller.save(update_fields=["blocked", "safety_hold"])

    if user:
        user.is_active = True
        user.save(update_fields=["is_active"])

    target_desc = phone or (user.username if user else "Unknown")
    log_admin_action(
        request,
        AdminActionLog.Action.UNBLOCK_USER,
        target_model="SellerProfile",
        target_id=seller.pk if seller else "",
        target_repr=target_desc,
        details=f"Unblocked user {target_desc} via report #{report.pk}. Phone ban lifted; account reactivated.",
    )
    return True, target_desc


def user_warn(seller_profile, admin_user, request=None, reason=""):
    """Warn a seller directly from User Management."""
    seller_profile.warning_count += 1
    seller_profile.last_warned_at = timezone.now()
    timestamp = timezone.now().strftime("%Y-%m-%d %H:%M")
    note = f"[{timestamp}] Warned by {admin_user.username}: {reason or 'Admin moderation warning'}"
    seller_profile.moderation_notes = f"{seller_profile.moderation_notes}\n{note}".strip()
    seller_profile.save(update_fields=["warning_count", "last_warned_at", "moderation_notes"])

    log_admin_action(
        request,
        AdminActionLog.Action.WARN_USER,
        target_model="SellerProfile",
        target_id=seller_profile.pk,
        target_repr=seller_profile.contact_label,
        details=f"Directly warned user {seller_profile.contact_label}. Reason: {reason or 'Direct admin warning'}. Total warnings: {seller_profile.warning_count}.",
    )
    return seller_profile.warning_count


def user_block(seller_profile, admin_user, request=None, reason=""):
    """Block a user from User Management: ban phone, hide listings, deactivate auth."""
    seller_profile.blocked = True
    seller_profile.save(update_fields=["blocked"])

    _ban_contacts(
        seller_profile.phone,
        seller_profile.user,
        reason or f"Banned by admin {admin_user.username}",
    )

    hidden_count = seller_profile.listings.filter(status=Listing.Status.ACTIVE).update(
        status=Listing.Status.HIDDEN
    )

    user = seller_profile.user
    if user:
        user.is_active = False
        user.save(update_fields=["is_active"])
        delete_user_sessions(user)

    log_admin_action(
        request,
        AdminActionLog.Action.BLOCK_USER,
        target_model="SellerProfile",
        target_id=seller_profile.pk,
        target_repr=seller_profile.contact_label,
        details=f"Blocked user {seller_profile.contact_label}. Banned phone/email; {hidden_count} active listings hidden; user deactivated.",
    )
    return hidden_count


def user_unblock(seller_profile, admin_user, request=None):
    """Unblock a user: remove phone ban, clear blocked & safety hold, restore auth user."""
    seller_profile.blocked = False
    seller_profile.safety_hold = False
    seller_profile.save(update_fields=["blocked", "safety_hold"])

    _unban_contacts(seller_profile.phone, seller_profile.user)

    user = seller_profile.user
    if user:
        user.is_active = True
        user.save(update_fields=["is_active"])

    log_admin_action(
        request,
        AdminActionLog.Action.UNBLOCK_USER,
        target_model="SellerProfile",
        target_id=seller_profile.pk,
        target_repr=seller_profile.contact_label,
        details=f"Unblocked user {seller_profile.contact_label}. Phone/email unbanned; safety hold cleared; auth user restored.",
    )
    return True


def assign_moderator_permissions(user):
    """Assign standard staff permissions to a moderator."""
    from django.contrib.auth.models import Permission

    perm_codenames = [
        "view_listing", "change_listing", "delete_listing",
        "view_marketplacereport", "change_marketplacereport",
        "view_sellerprofile", "change_sellerprofile",
        "view_city", "view_area", "view_category", "view_listingflagterm",
    ]
    perms = Permission.objects.filter(codename__in=perm_codenames)
    user.user_permissions.add(*perms)
