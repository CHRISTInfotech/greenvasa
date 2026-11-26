import re

from .models import ListingFlagTerm


def flag_terms_for_listing(listing):
    text = " ".join(
        [
            listing.title,
            listing.description,
            listing.area,
            listing.vehicle_brand,
            listing.vehicle_model,
        ]
    )
    normalized_text = re.sub(r"\s+", " ", text.casefold())
    return [
        term
        for term in ListingFlagTerm.objects.filter(is_active=True).values_list("term", flat=True)
        if re.search(rf"(?<!\w){re.escape(term.casefold())}(?!\w)", normalized_text)
    ]


def update_listing_review_flags(listing):
    matched_terms = flag_terms_for_listing(listing)
    listing.flagged_for_review = bool(matched_terms)
    listing.review_flag_terms = ", ".join(matched_terms)[:255]
