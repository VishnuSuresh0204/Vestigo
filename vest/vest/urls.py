"""
URL configuration for vest project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from myapp import views

urlpatterns = [
    path('admin/', admin.site.urls),
        path('', views.home, name='home'),
    path('login/', views.login, name='login'),
    path('logout/', views.logout, name='logout'),

    path('user-registration/', views.user_registration, name='user_registration'),
    path('shop-registration/', views.shop_registration, name='shop_registration'),


    # ==========================================
    # 2. ADMIN URLS
    # ==========================================

    path('admin-home/', views.admin_home, name='admin_home'),

    # Shop Management
    path('admin-shops/', views.admin_view_shops, name='admin_view_shops'),
    path('admin-pending-shops/', views.admin_pending_shops, name='admin_pending_shops'),
    path('admin-approve-shop/<int:id>/', views.admin_approve_shop, name='admin_approve_shop'),
    path('admin-reject-shop/<int:id>/', views.admin_reject_shop, name='admin_reject_shop'),
    path('admin-toggle-shop-block/<int:id>/', views.admin_toggle_shop_block, name='admin_toggle_shop_block'),

    # User Management
    path('admin-users/', views.admin_view_users, name='admin_view_users'),
    path('admin-user/<int:id>/', views.admin_view_user_details, name='admin_view_user_details'),

    # Category Management
    path('admin-categories/', views.admin_view_categories, name='admin_view_categories'),
    path('admin-add-category/', views.admin_add_category, name='admin_add_category'),
    path('admin-edit-category/<int:id>/', views.admin_edit_category, name='admin_edit_category'),
    path('admin-delete-category/<int:id>/', views.admin_delete_category, name='admin_delete_category'),

    # Offer and Discount Management
    path('admin-offers/', views.admin_view_offers, name='admin_view_offers'),
    path('admin-add-offer/', views.admin_add_offer, name='admin_add_offer'),
    path('admin-edit-offer/<int:id>/', views.admin_edit_offer, name='admin_edit_offer'),
    path('admin-delete-offer/<int:id>/', views.admin_delete_offer, name='admin_delete_offer'),

    # Feedback and Reports
    path('admin-feedback/', views.admin_view_feedback, name='admin_view_feedback'),
    path('admin-feedback/<int:id>/', views.admin_view_feedback_details, name='admin_view_feedback_details'),
    path('admin-reports/', views.admin_view_reports, name='admin_view_reports'),
    path('admin-update-report/<int:id>/', views.admin_update_report, name='admin_update_report'),


    # ==========================================
    # 3. USER URLS
    # ==========================================

    path('user-home/', views.user_home, name='user_home'),

    # Profile
    path('user-profile/', views.user_view_profile, name='user_view_profile'),
    path('user-edit-profile/', views.user_edit_profile, name='user_edit_profile'),
    path('user-update-location/', views.user_update_location, name='user_update_location'),

    # Nearby Shops
    path('user-nearby-shops/', views.user_nearby_shops, name='user_nearby_shops'),
    path('user-shop/<int:id>/', views.user_view_shop, name='user_view_shop'),

    # Product Search
    path('user-products/', views.user_view_products, name='user_view_products'),
    path('user-search-products/', views.user_search_products, name='user_search_products'),
    path('user-product/<int:id>/', views.user_view_product, name='user_view_product'),
    path('user-offers/', views.user_view_offers, name='user_view_offers'),
    path('user-image-search/', views.user_image_search, name='user_image_search'),

    # Enquiries
    path('user-send-enquiry/<int:id>/', views.user_send_enquiry, name='user_send_enquiry'),
    path('user-enquiries/', views.user_view_enquiries, name='user_view_enquiries'),

    # Chat
    path('user-open-chat/<int:id>/', views.user_open_chat, name='user_open_chat'),
    path('user-chat/<int:id>/', views.user_chat, name='user_chat'),
    path('user-chats/', views.user_view_chats, name='user_view_chats'),

    # Orders
    path('user-place-order/<int:id>/', views.user_place_order, name='user_place_order'),
    path('user-card-payment/<int:id>/', views.user_card_payment, name='user_card_payment'),
    path('user-order-history/', views.user_order_history, name='user_order_history'),
    path('user-order-details/<int:id>/', views.user_order_details, name='user_order_details'),

    # Feedback and Reports
    path('user-add-feedback/<int:id>/', views.user_add_feedback, name='user_add_feedback'),
    path('user-add-order-feedback/<int:id>/', views.user_add_order_feedback, name='user_add_order_feedback'),
    path('user-add-enquiry-feedback/<int:id>/', views.user_add_enquiry_feedback, name='user_add_enquiry_feedback'),
    path('user-feedbacks/', views.user_view_feedbacks, name='user_view_feedbacks'),
    path('user-edit-feedback/<int:id>/', views.user_edit_feedback, name='user_edit_feedback'),
    path('user-delete-feedback/<int:id>/', views.user_delete_feedback, name='user_delete_feedback'),
    path('user-report-shop/<int:id>/', views.user_report_shop, name='user_report_shop'),
    path('user-report-product/<int:id>/', views.user_report_product, name='user_report_product'),
    path('user-report-order/<int:id>/', views.user_report_order, name='user_report_order'),
    path('user-report-enquiry/<int:id>/', views.user_report_enquiry, name='user_report_enquiry'),
    path('user-reports/', views.user_view_reports, name='user_view_reports'),
    path('user-edit-report/<int:id>/', views.user_edit_report, name='user_edit_report'),
    path('user-delete-report/<int:id>/', views.user_delete_report, name='user_delete_report'),

    # Notifications
    path('user-notifications/', views.user_view_notifications, name='user_view_notifications'),


    # ==========================================
    # 4. SHOP URLS
    # ==========================================

    path('shop-home/', views.shop_home, name='shop_home'),

    # Profile
    path('shop-profile/', views.shop_view_profile, name='shop_view_profile'),
    path('shop-edit-profile/', views.shop_edit_profile, name='shop_edit_profile'),
    path('shop-update-location/', views.shop_update_location, name='shop_update_location'),
    path('shop-toggle-online-order/', views.shop_toggle_online_order, name='shop_toggle_online_order'),

    # Product Management
    path('shop-products/', views.shop_view_products, name='shop_view_products'),
    path('shop-add-product/', views.shop_add_product, name='shop_add_product'),
    path('shop-edit-product/<int:id>/', views.shop_edit_product, name='shop_edit_product'),
    path('shop-delete-product/<int:id>/', views.shop_delete_product, name='shop_delete_product'),
    path('shop-update-stock/<int:id>/', views.shop_update_stock, name='shop_update_stock'),
    path('shop-toggle-product-availability/<int:id>/', views.shop_toggle_product_availability, name='shop_toggle_product_availability'),

    # Enquiries
    path('shop-enquiries/', views.shop_view_enquiries, name='shop_view_enquiries'),
    path('shop-reply-enquiry/<int:id>/', views.shop_reply_enquiry, name='shop_reply_enquiry'),

    # Chat
    path('shop-chats/', views.shop_view_chats, name='shop_view_chats'),
    path('shop-chat/<int:id>/', views.shop_chat, name='shop_chat'),

    # Orders
    path('shop-orders/', views.shop_view_orders, name='shop_view_orders'),
    path('shop-order-details/<int:id>/', views.shop_order_details, name='shop_order_details'),
    path('shop-process-order/<int:id>/', views.shop_process_order, name='shop_process_order'),
    path('shop-update-order-status/<int:id>/', views.shop_update_order_status, name='shop_update_order_status'),

    # Sales Reports
    path('shop-daily-sales/', views.shop_daily_sales, name='shop_daily_sales'),
    path('shop-weekly-sales/', views.shop_weekly_sales, name='shop_weekly_sales'),
    path('shop-monthly-sales/', views.shop_monthly_sales, name='shop_monthly_sales'),

    # Notifications
    path('shop-notifications/', views.shop_view_notifications, name='shop_view_notifications'),


]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
