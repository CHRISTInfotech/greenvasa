from allauth.account.adapter import DefaultAccountAdapter
from django.urls import reverse


class CustomAccountAdapter(DefaultAccountAdapter):
    """Custom account adapter to redirect staff/admins to the administration dashboard."""

    def get_login_redirect_url(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            try:
                from .views import _set_privacy_consent
                from .models import SellerProfile
                profile, _ = SellerProfile.objects.get_or_create(user=user, defaults={"name": user.first_name})
                _set_privacy_consent(profile, request.session, agreed=True, version="1.0")
            except Exception:
                pass
            if user.is_staff or user.is_superuser:
                return reverse("dashboard_index")
        return super().get_login_redirect_url(request)
