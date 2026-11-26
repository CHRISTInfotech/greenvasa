"""Session lifetime policy for regular users and staff accounts."""


class SessionPolicyMiddleware:
    """Refresh authenticated session expiry on activity, with shorter staff sessions."""

    USER_SESSION_AGE = 60 * 60 * 24 * 30
    STAFF_SESSION_AGE = 60 * 30

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            age = self.STAFF_SESSION_AGE if user.is_staff or user.is_superuser else self.USER_SESSION_AGE
            request.session.set_expiry(age)

        return self.get_response(request)
