from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import AnyUserPasswordResetForm


urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("how-it-works/", views.how_it_works, name="how_it_works"),
    path("faq/", views.faq, name="faq"),
    path("contact/", views.contact, name="contact"),
    path("safety-tips/", views.safety_tips, name="safety_tips"),
    path("safety/", views.safety_tips, name="safety_tips_alias"),
    path("community-rules/", views.community_rules, name="community_rules"),
    path("prohibited-items/", views.prohibited_items, name="prohibited_items"),
    path("terms/", views.terms, name="terms"),
    path("privacy/", views.privacy, name="privacy"),
    path("login/", views.login_view, name="login"),
    path("signup/", views.signup_view, name="signup"),
    path("categories/", views.categories_index, name="categories"),
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="marketplace/password_reset_form.html",
            email_template_name="marketplace/password_reset_email.txt",
            subject_template_name="marketplace/password_reset_subject.txt",
            form_class=AnyUserPasswordResetForm,
            success_url=reverse_lazy("password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "password-reset/sent/",
        auth_views.PasswordResetDoneView.as_view(template_name="marketplace/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="marketplace/password_reset_confirm.html",
            success_url=reverse_lazy("password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(template_name="marketplace/password_reset_complete.html"),
        name="password_reset_complete",
    ),
    path("logout/", views.logout_view, name="logout"),
    path("profile/", views.profile_setup, name="profile_setup"),
    path("contact/<int:listing_id>/<str:method>/", views.contact_listing, name="contact_listing"),
    path("dashboard/listing/<int:listing_id>/renew/", views.renew_listing, name="renew_listing"),
    path("my-listings/", views.my_listings, name="my_listings"),
    path("favorites/", views.favorites, name="favorites"),
    path("alerts/", views.my_alerts, name="my_alerts"),
    path("alerts/<int:alert_id>/delete/", views.delete_alert, name="delete_alert"),
    path("alerts/stop/<str:token>/", views.alert_unsubscribe, name="alert_unsubscribe"),
    path("report/buyer/", views.report_buyer, name="report_buyer"),
    path("members/<int:seller_id>/", views.seller_public_profile, name="seller_public_profile"),
    path("report/listing/<int:listing_id>/", views.report_listing, name="report_listing"),
    path("report/seller/<int:seller_id>/", views.report_seller, name="report_seller"),
    path("admin/report-evidence/<int:report_id>/", views.report_evidence, name="report_evidence"),
    path("<slug:city_slug>/sell/", views.create_listing, name="create_listing"),
    path("<slug:city_slug>/sell/<int:listing_id>/edit/", views.edit_listing, name="edit_listing"),
    path("listing/<int:listing_id>/delete/", views.delete_listing, name="delete_listing"),
    path("listing/<int:listing_id>/status/<slug:status>/", views.update_listing_status, name="update_listing_status"),
    path("listing/<int:listing_id>/favorite/", views.toggle_favorite, name="toggle_favorite"),
    path("<slug:city_slug>/<slug:category_slug>/", views.category_listings, name="category_listings"),
    path(
        "<slug:city_slug>/<slug:category_slug>/<slug:listing_slug>-<int:listing_id>/",
        views.listing_detail,
        name="listing_detail",
    ),
    path("<slug:city_slug>/", views.city_home, name="city_home"),
]
