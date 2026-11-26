from django.urls import path
from . import dashboard_views

urlpatterns = [
    path("", dashboard_views.dashboard_index, name="dashboard_index"),
    path("moderation/", dashboard_views.dashboard_moderation, name="dashboard_moderation"),
    path("moderation/<int:listing_id>/<str:action>/", dashboard_views.dashboard_moderation_action, name="dashboard_moderation_action"),
    path("reports/", dashboard_views.dashboard_reports, name="dashboard_reports"),
    path("reports/<int:report_id>/<str:action>/", dashboard_views.dashboard_report_action, name="dashboard_report_action"),
    path("users/", dashboard_views.dashboard_users, name="dashboard_users"),
    path("users/<int:profile_id>/<str:action>/", dashboard_views.dashboard_user_action, name="dashboard_user_action"),
    path("catalog/", dashboard_views.dashboard_catalog, name="dashboard_catalog"),
    path("catalog/<str:entity>/<str:action>/", dashboard_views.dashboard_catalog_action, name="dashboard_catalog_action"),
    path("banned-words/", dashboard_views.dashboard_banned_words, name="dashboard_banned_words"),
    path("banned-words/<str:action>/", dashboard_views.dashboard_banned_words_action, name="dashboard_banned_words_action"),
    path("settings/", dashboard_views.dashboard_settings, name="dashboard_settings"),
    path("moderators/", dashboard_views.dashboard_moderators, name="dashboard_moderators"),
    path("audit-logs/", dashboard_views.dashboard_audit_logs, name="dashboard_audit_logs"),
]
