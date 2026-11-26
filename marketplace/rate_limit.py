from datetime import timedelta
from django.core.cache import cache
from django.utils import timezone


def get_client_ip(request):
    """Safely extract client IP from request, taking proxy headers into account."""
    if not request:
        return "127.0.0.1"
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "127.0.0.1")


def is_otp_request_rate_limited(request, phone):
    """
    Check if requesting an OTP is rate limited.
    Enforces:
    - Max 5 requests per hour per phone number
    - Max 10 requests per hour per IP address
    """
    ip = get_client_ip(request)

    # Check IP hourly limit (max 10 requests / hour)
    if ip:
        ip_key = f"rl:otp_req:ip:{ip}"
        ip_count = cache.get(ip_key, 0)
        if ip_count >= 10:
            return True, "Too many verification requests from your network. Please wait an hour before trying again."

    # Check phone hourly limit (max 5 requests / hour)
    phone_key = f"rl:otp_req:phone:{phone}"
    phone_count = cache.get(phone_key, 0)
    if phone_count >= 5:
        return True, "Too many code requests for this phone number. Please wait an hour before requesting another code."

    return False, ""


def record_otp_request(request, phone):
    """Increment rate limit counters for OTP requests."""
    ip = get_client_ip(request)
    if ip:
        ip_key = f"rl:otp_req:ip:{ip}"
        current_ip = cache.get(ip_key, 0)
        cache.set(ip_key, current_ip + 1, timeout=3600)

    phone_key = f"rl:otp_req:phone:{phone}"
    current_phone = cache.get(phone_key, 0)
    cache.set(phone_key, current_phone + 1, timeout=3600)


def is_otp_verify_rate_limited(request, phone):
    """
    Check if OTP verification attempts are rate-limited per IP.
    Enforces max 15 failed verification attempts per hour per IP.
    """
    ip = get_client_ip(request)
    if ip:
        ip_key = f"rl:otp_verify:ip:{ip}"
        ip_failures = cache.get(ip_key, 0)
        if ip_failures >= 15:
            return True, "Too many failed attempts from your network. Please wait 15 minutes before trying again."
    return False, ""


def record_otp_verify_failure(request):
    """Record a failed OTP verification attempt for the client IP."""
    ip = get_client_ip(request)
    if ip:
        ip_key = f"rl:otp_verify:ip:{ip}"
        current = cache.get(ip_key, 0)
        cache.set(ip_key, current + 1, timeout=900)


def is_listing_creation_rate_limited(request, seller_profile):
    """
    Check if seller is creating listings too rapidly.
    Enforces:
    - Max 5 listings per 10 minutes per seller profile
    - Max 10 listings per 10 minutes per IP address
    """
    now = timezone.now()
    recent_listings_count = seller_profile.listings.filter(
        created_at__gte=now - timedelta(minutes=10)
    ).count()

    if recent_listings_count >= 5:
        return True, "You are creating listings too quickly. Please wait a few minutes before posting again."

    ip = get_client_ip(request)
    if ip:
        ip_key = f"rl:listing_create:ip:{ip}"
        ip_count = cache.get(ip_key, 0)
        if ip_count >= 10:
            return True, "Too many listings posted from your network in a short time. Please wait a few minutes."

    return False, ""


def record_listing_creation(request, seller_profile):
    """Increment rate limit counters for listing creation."""
    ip = get_client_ip(request)
    if ip:
        ip_key = f"rl:listing_create:ip:{ip}"
        current = cache.get(ip_key, 0)
        cache.set(ip_key, current + 1, timeout=600)

