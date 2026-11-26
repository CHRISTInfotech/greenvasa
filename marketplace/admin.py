
from django.contrib import admin

from .models import (
    City,
    Area,
    SellerProfile,
    Category,
    BlockedPhone,
    BlockedEmail,
    Listing,
    ListingImage,
    ListingDetail,
    Favorite,
    AlertSubscription,
    ListingFlagTerm,
    MarketplaceReport,
    EmailOTP,
    MarketplaceSetting,
    ModeratorProfile,
    AdminActionLog,
)


admin.site.register(City)
admin.site.register(Area)
admin.site.register(SellerProfile)
admin.site.register(Category)
admin.site.register(BlockedPhone)
admin.site.register(BlockedEmail)
admin.site.register(Listing)
admin.site.register(ListingImage)
admin.site.register(ListingDetail)
admin.site.register(Favorite)
admin.site.register(AlertSubscription)
admin.site.register(ListingFlagTerm)
admin.site.register(MarketplaceReport)
admin.site.register(EmailOTP)
admin.site.register(MarketplaceSetting)
admin.site.register(ModeratorProfile)
admin.site.register(AdminActionLog)
