import logging

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db.models import Q
from django.urls import reverse

from .models import AlertSubscription

logger = logging.getLogger(__name__)
MAX_EMAILS_PER_LISTING = 50
SALT = "greenvasa-alert-unsubscribe"


def unsubscribe_token(subscription):
    return signing.dumps(subscription.pk, salt=SALT)


def subscription_from_token(token):
    try:
        pk = signing.loads(token, salt=SALT)
    except signing.BadSignature:
        return None
    return AlertSubscription.objects.filter(pk=pk).first()


def notify_alert_subscribers(listing, base_url):
    """Email people whose alert matches a new listing. Never raises."""
    try:
        subscriptions = (
            AlertSubscription.objects.filter(city=listing.city)
            .filter(Q(category__isnull=True) | Q(category=listing.category))
            .exclude(user=listing.seller.user)
            .select_related("user")
        )
        haystack = " ".join(
            [listing.title, listing.description, listing.item_brand, listing.vehicle_brand, listing.vehicle_model]
        ).lower()
        sent_to = set()
        for sub in subscriptions:
            if len(sent_to) >= MAX_EMAILS_PER_LISTING:
                break
            email = sub.user.email
            if not email or email in sent_to:
                continue
            if sub.keyword and sub.keyword.lower() not in haystack:
                continue
            sent_to.add(email)
            unsubscribe = base_url + reverse("alert_unsubscribe", args=[unsubscribe_token(sub)])
            send_mail(
                subject=f"New in {listing.city.name}: {listing.title}",
                message=(
                    f"{listing.title} - Rs {listing.price}\n"
                    f"{listing.category.name}, {listing.area or listing.city.name}\n\n"
                    f"See it: {base_url}{listing.get_absolute_url()}\n\n"
                    f"You get this because you asked for GreenVasa alerts.\n"
                    f"Stop this alert: {unsubscribe}"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                fail_silently=True,
            )
    except Exception:
        logger.exception("Could not send listing alerts")
