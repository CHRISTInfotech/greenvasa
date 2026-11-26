from .models import Category, City


def site_context(request):
    active_cities = City.objects.filter(is_active=True)
    current_city = None

    if request.resolver_match and "city_slug" in request.resolver_match.kwargs:
        city_slug = request.resolver_match.kwargs["city_slug"]
        current_city = active_cities.filter(slug=city_slug).first()

    if not current_city and request.user.is_authenticated:
        profile = getattr(request.user, "seller_profile", None)
        if profile and profile.city and profile.city.is_active:
            current_city = profile.city

    if not current_city:
        current_city = active_cities.first()

    return {
        "nav_categories": Category.objects.filter(is_active=True),
        "active_cities": active_cities,
        "current_city": current_city,
    }
