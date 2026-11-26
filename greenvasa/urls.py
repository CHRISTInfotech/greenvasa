from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps import Sitemap
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from django.views.generic import RedirectView
from marketplace.models import Listing
from marketplace.admin_views import (
    bulk_add_areas_view,
    bulk_add_banned_words_view,
    moderation_action_view,
    moderation_queue_view,
    report_action_view,
    reports_queue_view,
    user_management_action_view,
)
from marketplace.views import report_evidence, service_worker, user_dashboard


class ListingSitemap(Sitemap):
    changefreq = "daily"

    def items(self):
        return Listing.objects.filter(status=Listing.Status.ACTIVE).select_related("city", "category")

    def lastmod(self, obj):
        return obj.updated_at

    def location(self, obj):
        return obj.get_absolute_url()


def robots_txt(request):
    body = (
        "User-agent: *\n"
        "Disallow: /admin/\n"
        "Disallow: /adminpanel/\n"
        "Disallow: /administration/\n"
        "Disallow: /dashboard/\n"
        "Disallow: /my-listings/\n"
        "Disallow: /profile/\n"
        "Sitemap: %s\n"
    ) % request.build_absolute_uri("/sitemap.xml")
    return HttpResponse(body, content_type="text/plain")


urlpatterns = [
    path("favicon.ico", RedirectView.as_view(url=settings.STATIC_URL + "images/icon.svg", permanent=True)),
    path("robots.txt", robots_txt),
    path("sitemap.xml", sitemap, {"sitemaps": {"listings": ListingSitemap}}),
    path("administration/", RedirectView.as_view(url="/administration/dashboard/", permanent=False)),
    path("administration/dashboard/", include("marketplace.dashboard_urls")),
    path("dashboard/", user_dashboard, name="user_dashboard"),
    path("backoffice/", RedirectView.as_view(url="/administration/dashboard/", permanent=False)),
    path("admin/moderation-queue/", moderation_queue_view, name="admin_moderation_queue"),
    path("admin/moderation-queue/<int:listing_id>/<str:action>/", moderation_action_view, name="admin_moderation_action"),
    path("admin/reports-queue/", reports_queue_view, name="admin_reports_queue"),
    path("admin/reports-queue/<int:report_id>/<str:action>/", report_action_view, name="admin_report_action"),
    path("admin/user-action/<int:profile_id>/<str:action>/", user_management_action_view, name="admin_user_action"),
    path("admin/bulk-add-areas/", bulk_add_areas_view, name="admin_bulk_add_areas"),
    path("admin/bulk-add-banned-words/", bulk_add_banned_words_view, name="admin_bulk_add_banned_words"),
    path("admin/report-evidence/<int:report_id>/", report_evidence, name="report_evidence"),
    path("admin/", RedirectView.as_view(url="/administration/dashboard/", permanent=False)),
    path("adminpanel/", admin.site.urls),
    path("service-worker.js", service_worker, name="service_worker"),
    path("accounts/", include("allauth.urls")),
    path("", include("marketplace.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
