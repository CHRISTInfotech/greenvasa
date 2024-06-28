from django.urls import path

from . import views

app_name='main'

urlpatterns = [
    path('', views.index, name='index'),
    path('login/', views.g_login, name='g_login'),
    path('sign_up/', views.g_sign_up, name='g_sign_up'),
    path('match_otp/<str:id>/', views.match_otp, name='match_otp'),
    path('logout/', views.logoutUser, name='logout'),
    path('products/', views.products, name='products'),
    path('about-us/', views.aboutUs, name='aboutUs'),
    path('rules/', views.rules, name='rules'),
    path('products_details/<str:product>', views.product_details,name='product-details'),
    path('userMarkSold/<str:product>', views.userMarkSold,name='userMarkSold'),
    path('admin/dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin/products/', views.products_admin, name='admin_products'),
    path('admin/live_products/', views.products_live_admin, name='admin_live_products'),
    path('admin/deleted_products/', views.products_deleted_admin, name='admin_deleted_products'),
    path('admin/sold_products/', views.products_sold_admin, name='admin_sold_products'),
    path('seller/', views.g_seller, name='seller'),
    path('yourProducts/',views.yourProducts,name='yourProducts'),
    path('success/<str:product>', views.productAdded, name='success'),
    path('admin/products_details/<str:product>', views.product_details_admin,name='admin-product-detail'),
    path('admin/live_products_details/<int:id>', views.product_live_details_admin),
    path('admin/deleted_products_details/<int:id>', views.deleted_product_details_admin),
]