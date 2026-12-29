
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.db import transaction
from django.db.models import Q, Sum, Count
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.http import JsonResponse
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from decimal import Decimal, InvalidOperation
from datetime import timedelta
import math
import uuid

from .models import *


# ==========================================
# COMMON HELPER FUNCTIONS
# ==========================================

def check_admin(request):

    if 'userid' not in request.session:
        return None

    admin = Login.objects.filter(
        id=request.session['userid'],
        user_type='Admin',
        is_active=True
    ).first()

    return admin


def check_user(request):

    if 'userid' not in request.session:
        return None

    user = Login.objects.filter(
        id=request.session['userid'],
        user_type='User',
        is_active=True
    ).first()

    if not user:
        return None

    if not UserRegistration.objects.filter(login=user).exists():
        return None

    return user


def check_shop(request):

    if 'userid' not in request.session:
        return None

    shop_login = Login.objects.filter(
        id=request.session['userid'],
        user_type='Shop',
        is_active=True
    ).first()

    if not shop_login:
        return None

    shop = ShopRegistration.objects.filter(
        login=shop_login,
        approval_status='approved',
        is_blocked=False
    ).first()

    return shop_login if shop else None


def get_user_profile(request):

    return UserRegistration.objects.get(
        login_id=request.session['userid']
    )


def get_shop_profile(request):

    return ShopRegistration.objects.get(
        login_id=request.session['userid']
    )


def is_valid_phone(phone):

    return phone.isdigit() and len(phone) == 10


def create_notification(recipient, title, message):

    Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message
    )


def get_product_pricing(product):
    """Compute active offers and best discounted price for a product."""
    now = timezone.now()
    offers = list(
        Offer.objects.filter(
            is_active=True,
            start_date__lte=now,
            end_date__gte=now
        ).filter(
            Q(apply_to_all_products=True)
            | Q(apply_to_all_categories=True)
            | Q(apply_to_all_shops=True)
            | Q(product=product)
            | Q(products=product)
            | Q(category=product.category)
            | Q(categories=product.category)
            | Q(shop=product.shop)
            | Q(shops=product.shop)
        ).distinct().order_by('-created_at')
    )

    original_price = product.price
    best_price = original_price
    best_offer = None

    for offer in offers:
        if offer.discount_type == 'percentage':
            discount = (original_price * offer.discount_value) / Decimal('100')
        else:
            discount = offer.discount_value

        candidate = max(
            Decimal('0.00'),
            (original_price - discount).quantize(Decimal('0.01'))
        )
        if candidate < best_price:
            best_price = candidate
            best_offer = offer

    return {
        'original_price': original_price,
        'discounted_price': best_price,
        'discount_amount': (original_price - best_price).quantize(Decimal('0.01')),
        'best_offer': best_offer,
        'offers': offers,
    }


def attach_offer_pricing(products):
    """Attach discounted_price and best_offer attributes to a sequence of products."""
    product_list = list(products)
    for prod in product_list:
        pricing = get_product_pricing(prod)
        prod.discounted_price = pricing['discounted_price']
        prod.best_offer = pricing['best_offer']
        prod.discount_amount = pricing['discount_amount']
    return product_list


# ==========================================
# 1. HOME
# ==========================================

def home(request):

    categories = Category.objects.filter(is_active=True)

    return render(
        request,
        'index.html',
        {'categories': categories}
    )


# ==========================================
# 2. LOGIN
# ==========================================

def login(request):

    if request.method == 'POST':

        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is None:

            messages.error(request, 'Invalid username or password.')

            return redirect('login')

        if not user.is_active:

            messages.error(request, 'Your account is inactive.')

            return redirect('login')

        if user.user_type == 'Admin':

            if not user.is_superuser and not user.is_staff:

                messages.error(request, 'Admin access is not permitted.')

                return redirect('login')

            auth_login(request, user)

            request.session['userid'] = user.id
            request.session['username'] = user.username
            request.session['usertype'] = 'Admin'

            return redirect('admin_home')

        elif user.user_type == 'User':

            if not UserRegistration.objects.filter(login=user).exists():

                messages.error(request, 'User profile not found.')

                return redirect('login')

            auth_login(request, user)

            request.session['userid'] = user.id
            request.session['username'] = user.username
            request.session['usertype'] = 'User'

            return redirect('user_home')

        elif user.user_type == 'Shop':

            shop = ShopRegistration.objects.filter(login=user).first()

            if not shop:

                messages.error(request, 'Shop profile not found.')

                return redirect('login')

            if shop.approval_status != 'approved':

                messages.warning(
                    request,
                    'Your shop registration is not yet approved.'
                )

                return redirect('login')

            if shop.is_blocked:

                messages.error(
                    request,
                    'Your shop account has been blocked.'
                )

                return redirect('login')

            auth_login(request, user)

            request.session['userid'] = user.id
            request.session['username'] = user.username
            request.session['usertype'] = 'Shop'

            return redirect('shop_home')

        messages.error(request, 'Invalid account type.')

    return render(request, 'login.html')


# ==========================================
# 3. LOGOUT
# ==========================================

def logout(request):

    auth_logout(request)
    request.session.flush()

    return redirect('login')


# ==========================================
# 4. USER REGISTRATION
# ==========================================

def user_registration(request):

    if request.method == 'POST':

        name = request.POST.get('name', '').strip()
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')
        profile_image = request.FILES.get('profile_image')

        try:

            validate_email(email)

            if not all([name, username, email, password, confirm_password]):
                raise ValueError('Please fill in all required fields.')

            if phone and not is_valid_phone(phone):
                raise ValueError('Enter a valid 10-digit phone number.')

            if password != confirm_password:
                raise ValueError('Passwords do not match.')

            if Login.objects.filter(username=username).exists():
                raise ValueError('Username already exists.')

            if Login.objects.filter(email=email).exists():
                raise ValueError('Email already exists.')

            if UserRegistration.objects.filter(email=email).exists():
                raise ValueError('Email already registered.')

            with transaction.atomic():

                login_obj = Login.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    view_pass=password,
                    user_type='User',
                    is_active=True
                )

                UserRegistration.objects.create(
                    login=login_obj,
                    name=name,
                    email=email,
                    phone=phone,
                    address=address,
                    profile_image=profile_image
                )

            messages.success(request, 'User registration completed.')

            return redirect('login')

        except (ValueError, ValidationError) as e:

            messages.error(request, str(e))

    return render(request, 'USER/registration.html')


# ==========================================
# 5. SHOP REGISTRATION
# ==========================================

def shop_registration(request):

    if request.method == 'POST':

        shop_name = request.POST.get('shop_name', '').strip()
        owner_name = request.POST.get('owner_name', '').strip()
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        description = request.POST.get('description', '')
        address = request.POST.get('address', '').strip()
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')
        shop_image = request.FILES.get('shop_image')

        try:

            validate_email(email)

            if not all([
                shop_name, owner_name, username,
                email, phone, address, password, confirm_password
            ]):
                raise ValueError('Please fill in all required fields.')

            if not is_valid_phone(phone):
                raise ValueError('Enter a valid 10-digit phone number.')

            if password != confirm_password:
                raise ValueError('Passwords do not match.')

            if Login.objects.filter(username=username).exists():
                raise ValueError('Username already exists.')

            if Login.objects.filter(email=email).exists():
                raise ValueError('Email already exists.')

            if ShopRegistration.objects.filter(email=email).exists():
                raise ValueError('Shop email already registered.')

            with transaction.atomic():

                login_obj = Login.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    view_pass=password,
                    user_type='Shop',
                    is_active=True
                )

                ShopRegistration.objects.create(
                    login=login_obj,
                    shop_name=shop_name,
                    owner_name=owner_name,
                    email=email,
                    phone=phone,
                    description=description,
                    address=address,
                    shop_image=shop_image,
                    approval_status='pending'
                )

            messages.success(
                request,
                'Shop registration submitted. Wait for admin approval.'
            )

            return redirect('login')

        except (ValueError, ValidationError) as e:

            messages.error(request, str(e))

    return render(request, 'SHOP/registration.html')


# ==========================================
# 6. ADMIN DASHBOARD
# ==========================================

def admin_home(request):

    if not check_admin(request):
        return redirect('login')

    context = {
        'total_users': UserRegistration.objects.count(),
        'total_shops': ShopRegistration.objects.count(),
        'pending_shops': ShopRegistration.objects.filter(
            approval_status='pending'
        ).count(),
        'approved_shops': ShopRegistration.objects.filter(
            approval_status='approved'
        ).count(),
        'total_products': Product.objects.count(),
        'total_orders': Order.objects.count(),
        'pending_reports': Report.objects.filter(
            status='pending'
        ).count()
    }

    return render(request, 'ADMIN/home.html', context)


# ==========================================
# 7. ADMIN VIEW SHOPS
# ==========================================

def admin_view_shops(request):

    if not check_admin(request):
        return redirect('login')

    shops = ShopRegistration.objects.select_related(
        'login'
    ).order_by('-registered_at')

    return render(
        request,
        'ADMIN/view_shops.html',
        {'shops': shops}
    )


# ==========================================
# 8. ADMIN PENDING SHOPS
# ==========================================

def admin_pending_shops(request):

    if not check_admin(request):
        return redirect('login')

    shops = ShopRegistration.objects.filter(
        approval_status='pending'
    ).order_by('-registered_at')

    return render(
        request,
        'ADMIN/pending_shops.html',
        {'shops': shops}
    )


# ==========================================
# 9. ADMIN APPROVE SHOP
# ==========================================

def admin_approve_shop(request, id):

    if not check_admin(request):
        return redirect('login')

    if request.method == 'POST':

        shop = get_object_or_404(ShopRegistration, id=id)

        shop.approval_status = 'approved'
        shop.save()

        create_notification(
            shop.login,
            'Shop Approved',
            'Your shop registration has been approved.'
        )

        messages.success(request, 'Shop approved successfully.')

    return redirect('admin_pending_shops')


# ==========================================
# 10. ADMIN REJECT SHOP
# ==========================================

def admin_reject_shop(request, id):

    if not check_admin(request):
        return redirect('login')

    if request.method == 'POST':

        shop = get_object_or_404(ShopRegistration, id=id)

        shop.approval_status = 'rejected'
        shop.save()

        create_notification(
            shop.login,
            'Shop Rejected',
            'Your shop registration has been rejected.'
        )

        messages.warning(request, 'Shop registration rejected.')

    return redirect('admin_pending_shops')


# ==========================================
# 11. ADMIN BLOCK / UNBLOCK SHOP
# ==========================================

def admin_toggle_shop_block(request, id):

    if not check_admin(request):
        return redirect('login')

    if request.method == 'POST':

        shop = get_object_or_404(ShopRegistration, id=id)

        shop.is_blocked = not shop.is_blocked
        shop.save()

        if shop.is_blocked:

            create_notification(
                shop.login,
                'Shop Blocked',
                'Your shop account has been blocked.'
            )

            messages.warning(request, 'Shop blocked.')

        else:

            create_notification(
                shop.login,
                'Shop Unblocked',
                'Your shop account has been unblocked.'
            )

            messages.success(request, 'Shop unblocked.')

    return redirect('admin_view_shops')


# ==========================================
# 12. ADMIN VIEW USERS
# ==========================================

def admin_view_users(request):

    if not check_admin(request):
        return redirect('login')

    users = UserRegistration.objects.select_related(
        'login'
    ).order_by('-created_at')

    return render(
        request,
        'ADMIN/view_users.html',
        {'users': users}
    )


# ==========================================
# 13. ADMIN VIEW USER DETAILS
# ==========================================

def admin_view_user_details(request, id):

    if not check_admin(request):
        return redirect('login')

    user = get_object_or_404(UserRegistration, id=id)

    return render(
        request,
        'ADMIN/user_details.html',
        {'user': user}
    )


# ==========================================
# 14. ADMIN VIEW CATEGORIES
# ==========================================

def admin_view_categories(request):

    if not check_admin(request):
        return redirect('login')

    categories = Category.objects.all().order_by('-created_at')

    return render(
        request,
        'ADMIN/view_categories.html',
        {'categories': categories}
    )


# ==========================================
# 15. ADMIN ADD CATEGORY
# ==========================================

def admin_add_category(request):

    if not check_admin(request):
        return redirect('login')

    if request.method == 'POST':

        name = request.POST.get('name', '').strip()

        if not name:

            messages.error(request, 'Category name is required.')

        elif Category.objects.filter(name__iexact=name).exists():

            messages.error(request, 'Category already exists.')

        else:

            Category.objects.create(
                name=name,
                description=request.POST.get('description', ''),
                image=request.FILES.get('image'),
                is_active=True
            )

            messages.success(request, 'Category added.')

            return redirect('admin_view_categories')

    return render(request, 'ADMIN/add_category.html')


# ==========================================
# 16. ADMIN EDIT CATEGORY
# ==========================================

def admin_edit_category(request, id):

    if not check_admin(request):
        return redirect('login')

    category = get_object_or_404(Category, id=id)

    if request.method == 'POST':

        name = request.POST.get('name', '').strip()

        if not name:

            messages.error(request, 'Category name is required.')

        elif Category.objects.filter(
            name__iexact=name
        ).exclude(id=id).exists():

            messages.error(request, 'Category name already exists.')

        else:

            category.name = name
            category.description = request.POST.get('description', '')
            category.is_active = request.POST.get('is_active') == 'on'

            if request.FILES.get('image'):
                category.image = request.FILES.get('image')

            category.save()

            messages.success(request, 'Category updated.')

            return redirect('admin_view_categories')

    return render(
        request,
        'ADMIN/edit_category.html',
        {'category': category}
    )


# ==========================================
# 17. ADMIN DELETE CATEGORY
# ==========================================

def admin_delete_category(request, id):

    if not check_admin(request):
        return redirect('login')

    if request.method == 'POST':

        category = get_object_or_404(Category, id=id)

        if category.products.exists():

            messages.error(
                request,
                'Cannot delete category because products are linked to it.'
            )

        else:

            category.delete()

            messages.success(request, 'Category deleted.')

    return redirect('admin_view_categories')


# ==========================================
# 18. ADMIN VIEW OFFERS
# ==========================================

def admin_view_offers(request):

    if not check_admin(request):
        return redirect('login')

    offers = Offer.objects.select_related(
        'category', 'product', 'shop'
    ).prefetch_related('categories', 'products', 'shops').order_by('-created_at')

    return render(
        request,
        'ADMIN/view_offers.html',
        {'offers': offers}
    )


# ==========================================
# 19. ADMIN ADD OFFER / DISCOUNT
# ==========================================

def admin_add_offer(request):

    if not check_admin(request):
        return redirect('login')

    categories = Category.objects.filter(is_active=True)
    products = Product.objects.filter(is_available=True)
    shops = ShopRegistration.objects.filter(
        approval_status='approved',
        is_blocked=False
    )

    if request.method == 'POST':

        try:

            title = request.POST.get('title', '').strip()
            discount_type = request.POST.get('discount_type')
            discount_value = Decimal(request.POST.get('discount_value'))

            start_date = parse_datetime(request.POST.get('start_date', ''))
            end_date = parse_datetime(request.POST.get('end_date', ''))

            if not title:
                raise ValueError('Offer title is required.')

            if discount_type not in ['percentage', 'fixed']:
                raise ValueError('Invalid discount type.')

            if discount_value <= 0:
                raise ValueError('Discount must be greater than zero.')

            if discount_type == 'percentage' and discount_value > 100:
                raise ValueError('Percentage discount cannot exceed 100.')

            if not start_date or not end_date:
                raise ValueError('Enter valid offer dates.')

            if timezone.is_naive(start_date):
                start_date = timezone.make_aware(start_date)

            if timezone.is_naive(end_date):
                end_date = timezone.make_aware(end_date)

            if end_date <= start_date:
                raise ValueError('End date must be after start date.')

            if end_date <= timezone.now():
                raise ValueError('Offer end date must be in the future.')

            apply_to_all_categories = request.POST.get('apply_to_all_categories') == 'on'
            apply_to_all_products = request.POST.get('apply_to_all_products') == 'on'
            apply_to_all_shops = request.POST.get('apply_to_all_shops') == 'on'

            category_ids = [cid for cid in request.POST.getlist('categories') if cid]
            if not category_ids and request.POST.get('category'):
                category_ids = [request.POST.get('category')]

            product_ids = [pid for pid in request.POST.getlist('products') if pid]
            if not product_ids and request.POST.get('product'):
                product_ids = [request.POST.get('product')]

            shop_ids = [sid for sid in request.POST.getlist('shops') if sid]
            if not shop_ids and request.POST.get('shop'):
                shop_ids = [request.POST.get('shop')]

            selected_categories = Category.objects.filter(id__in=category_ids)
            selected_products = Product.objects.filter(id__in=product_ids)
            selected_shops = ShopRegistration.objects.filter(id__in=shop_ids)

            offer = Offer.objects.create(
                title=title,
                description=request.POST.get('description', ''),
                discount_type=discount_type,
                discount_value=discount_value,
                start_date=start_date,
                end_date=end_date,
                category=selected_categories.first() if len(category_ids) == 1 and not apply_to_all_categories else None,
                product=selected_products.first() if len(product_ids) == 1 and not apply_to_all_products else None,
                shop=selected_shops.first() if len(shop_ids) == 1 and not apply_to_all_shops else None,
                apply_to_all_categories=apply_to_all_categories,
                apply_to_all_products=apply_to_all_products,
                apply_to_all_shops=apply_to_all_shops,
                is_active=True
            )

            if not apply_to_all_categories and category_ids:
                offer.categories.set(selected_categories)
            if not apply_to_all_products and product_ids:
                offer.products.set(selected_products)
            if not apply_to_all_shops and shop_ids:
                offer.shops.set(selected_shops)

            messages.success(request, 'Offer / discount added.')

            return redirect('admin_view_offers')

        except (ValueError, TypeError, InvalidOperation) as e:

            messages.error(request, str(e))

    return render(
        request,
        'ADMIN/add_offer.html',
        {
            'categories': categories,
            'products': products,
            'shops': shops
        }
    )


# ==========================================
# 20. ADMIN EDIT OFFER
# ==========================================

def admin_edit_offer(request, id):

    if not check_admin(request):
        return redirect('login')

    offer = get_object_or_404(Offer, id=id)

    categories = Category.objects.filter(is_active=True)
    products = Product.objects.filter(is_available=True)
    shops = ShopRegistration.objects.filter(
        approval_status='approved',
        is_blocked=False
    )

    if request.method == 'POST':

        try:

            discount_value = Decimal(request.POST.get('discount_value'))
            discount_type = request.POST.get('discount_type')

            start_date = parse_datetime(request.POST.get('start_date', ''))
            end_date = parse_datetime(request.POST.get('end_date', ''))

            if discount_type not in ['percentage', 'fixed']:
                raise ValueError('Invalid discount type.')

            if discount_value <= 0:
                raise ValueError('Discount must be greater than zero.')

            if discount_type == 'percentage' and discount_value > 100:
                raise ValueError('Percentage discount cannot exceed 100.')

            if not start_date or not end_date or end_date <= start_date:
                raise ValueError('Enter valid offer dates.')

            if timezone.is_naive(start_date):
                start_date = timezone.make_aware(start_date)

            if timezone.is_naive(end_date):
                end_date = timezone.make_aware(end_date)

            offer.title = request.POST.get('title', '').strip()
            offer.description = request.POST.get('description', '')
            offer.discount_type = discount_type
            offer.discount_value = discount_value
            offer.start_date = start_date
            offer.end_date = end_date
            offer.is_active = request.POST.get('is_active') == 'on'

            apply_to_all_categories = request.POST.get('apply_to_all_categories') == 'on'
            apply_to_all_products = request.POST.get('apply_to_all_products') == 'on'
            apply_to_all_shops = request.POST.get('apply_to_all_shops') == 'on'

            category_ids = [cid for cid in request.POST.getlist('categories') if cid]
            if not category_ids and request.POST.get('category'):
                category_ids = [request.POST.get('category')]

            product_ids = [pid for pid in request.POST.getlist('products') if pid]
            if not product_ids and request.POST.get('product'):
                product_ids = [request.POST.get('product')]

            shop_ids = [sid for sid in request.POST.getlist('shops') if sid]
            if not shop_ids and request.POST.get('shop'):
                shop_ids = [request.POST.get('shop')]

            selected_categories = Category.objects.filter(id__in=category_ids)
            selected_products = Product.objects.filter(id__in=product_ids)
            selected_shops = ShopRegistration.objects.filter(id__in=shop_ids)

            offer.apply_to_all_categories = apply_to_all_categories
            offer.apply_to_all_products = apply_to_all_products
            offer.apply_to_all_shops = apply_to_all_shops
            offer.category = selected_categories.first() if len(category_ids) == 1 and not apply_to_all_categories else None
            offer.product = selected_products.first() if len(product_ids) == 1 and not apply_to_all_products else None
            offer.shop = selected_shops.first() if len(shop_ids) == 1 and not apply_to_all_shops else None

            offer.save()

            if apply_to_all_categories:
                offer.categories.clear()
            else:
                offer.categories.set(selected_categories)

            if apply_to_all_products:
                offer.products.clear()
            else:
                offer.products.set(selected_products)

            if apply_to_all_shops:
                offer.shops.clear()
            else:
                offer.shops.set(selected_shops)

            messages.success(request, 'Offer updated.')

            return redirect('admin_view_offers')

        except (ValueError, TypeError, InvalidOperation) as e:

            messages.error(request, str(e))

    return render(
        request,
        'ADMIN/edit_offer.html',
        {
            'offer': offer,
            'categories': categories,
            'products': products,
            'shops': shops
        }
    )


# ==========================================
# 21. ADMIN DELETE OFFER
# ==========================================

def admin_delete_offer(request, id):

    if not check_admin(request):
        return redirect('login')

    if request.method == 'POST':

        offer = get_object_or_404(Offer, id=id)
        offer.delete()

        messages.success(request, 'Offer deleted.')

    return redirect('admin_view_offers')


# ==========================================
# 22. ADMIN VIEW FEEDBACK
# ==========================================

def admin_view_feedback(request):

    if not check_admin(request):
        return redirect('login')

    feedbacks = Feedback.objects.select_related(
        'user', 'shop', 'order', 'enquiry'
    ).order_by('-created_at')

    return render(
        request,
        'ADMIN/view_feedback.html',
        {'feedbacks': feedbacks}
    )


def admin_view_feedback_details(request, id):

    if not check_admin(request):
        return redirect('login')

    feedback = get_object_or_404(
        Feedback.objects.select_related(
            'user', 'shop', 'order', 'enquiry'
        ).prefetch_related('order__items__product'),
        id=id
    )

    return render(
        request,
        'ADMIN/feedback_details.html',
        {'feedback': feedback}
    )


# ==========================================
# 23. ADMIN VIEW REPORTS
# ==========================================

def admin_view_reports(request):

    if not check_admin(request):
        return redirect('login')

    reports = Report.objects.select_related(
        'user', 'shop', 'product', 'order', 'enquiry'
    ).order_by('-created_at')

    return render(
        request,
        'ADMIN/view_reports.html',
        {'reports': reports}
    )


# ==========================================
# 24. ADMIN UPDATE REPORT
# ==========================================

def admin_update_report(request, id):

    if not check_admin(request):
        return redirect('login')

    report = get_object_or_404(
        Report.objects.select_related(
            'user', 'shop', 'product', 'order', 'enquiry'
        ).prefetch_related('order__items__product'),
        id=id
    )

    if request.method == 'POST':

        status = request.POST.get('status')

        allowed_status = [
            'pending', 'reviewing', 'resolved', 'rejected'
        ]

        if status not in allowed_status:

            messages.error(request, 'Invalid report status.')

        else:

            report.status = status
            report.admin_remarks = request.POST.get('admin_remarks', '')
            report.save()

            create_notification(
                report.user.login,
                'Report Updated',
                'Your report status is now ' + status + '.'
            )

            messages.success(request, 'Report updated.')

            return redirect('admin_view_reports')

    return render(
        request,
        'ADMIN/update_report.html',
        {'report': report}
    )



# ==========================================
# 25. USER DASHBOARD
# ==========================================

def user_home(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    context = {
        'profile': profile,
        'total_orders': Order.objects.filter(user=profile).count(),
        'total_enquiries': Enquiry.objects.filter(user=profile).count(),
        'total_feedback': Feedback.objects.filter(user=profile).count()
    }

    return render(request, 'USER/home.html', context)


# ==========================================
# 26. VIEW USER PROFILE
# ==========================================

def user_view_profile(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    return render(
        request,
        'USER/view_profile.html',
        {'profile': profile}
    )


# ==========================================
# 27. EDIT USER PROFILE
# ==========================================

def user_edit_profile(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    if request.method == 'POST':

        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()

        if not name or not email:

            messages.error(request, 'Name and email are required.')

        elif phone and not is_valid_phone(phone):

            messages.error(request, 'Enter a valid 10-digit phone number.')

        elif UserRegistration.objects.filter(
            email=email
        ).exclude(id=profile.id).exists():

            messages.error(request, 'Email already exists.')

        else:

            profile.name = name
            profile.email = email
            profile.phone = request.POST.get('phone', '')
            profile.address = request.POST.get('address', '')

            if request.FILES.get('profile_image'):
                profile.profile_image = request.FILES['profile_image']

            profile.save()

            profile.login.email = email
            profile.login.save()

            messages.success(request, 'Profile updated.')

            return redirect('user_view_profile')

    return render(
        request,
        'USER/edit_profile.html',
        {'profile': profile}
    )


# ==========================================
# 28. UPDATE USER GPS LOCATION
# ==========================================

def user_update_location(request):

    if not check_user(request):
        return JsonResponse({'status': 'error'}, status=401)

    if request.method == 'POST':

        try:

            profile = get_user_profile(request)

            latitude = Decimal(request.POST.get('latitude'))
            longitude = Decimal(request.POST.get('longitude'))

            if not (-90 <= latitude <= 90):
                raise ValueError

            if not (-180 <= longitude <= 180):
                raise ValueError

            profile.latitude = latitude
            profile.longitude = longitude
            profile.save()

            return JsonResponse({
                'status': 'success',
                'message': 'Location saved.'
            })

        except (ValueError, TypeError, InvalidOperation):

            return JsonResponse({
                'status': 'error',
                'message': 'Invalid coordinates.'
            }, status=400)

    return JsonResponse({'status': 'error'}, status=405)


# ==========================================
# 29. HAVERSINE DISTANCE
# ==========================================

def calculate_distance(lat1, lon1, lat2, lon2):

    radius = 6371

    lat1 = math.radians(float(lat1))
    lon1 = math.radians(float(lon1))
    lat2 = math.radians(float(lat2))
    lon2 = math.radians(float(lon2))

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return radius * c


# ==========================================
# 30. NEARBY SHOPS
# ==========================================

def user_nearby_shops(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    if profile.latitude is None or profile.longitude is None:

        messages.warning(request, 'Please share your location.')

        return redirect('user_view_profile')

    shops = ShopRegistration.objects.filter(
        approval_status='approved',
        is_blocked=False,
        latitude__isnull=False,
        longitude__isnull=False
    )

    nearby_shops = []

    for shop in shops:

        distance = calculate_distance(
            profile.latitude,
            profile.longitude,
            shop.latitude,
            shop.longitude
        )

        if distance <= 25:

            shop.distance = round(distance, 2)
            nearby_shops.append(shop)

    nearby_shops.sort(key=lambda x: x.distance)

    return render(
        request,
        'USER/nearby_shops.html',
        {'shops': nearby_shops}
    )


# ==========================================
# 31. VIEW SHOP DETAILS
# ==========================================

def user_view_shop(request, id):

    if not check_user(request):
        return redirect('login')

    shop = get_object_or_404(
        ShopRegistration,
        id=id,
        approval_status='approved',
        is_blocked=False
    )

    products = attach_offer_pricing(
        Product.objects.filter(
            shop=shop,
            is_available=True,
            stock__gt=0,
            category__is_active=True
        ).select_related('category')
    )

    return render(
        request,
        'USER/shop_details.html',
        {
            'shop': shop,
            'products': products
        }
    )


# ==========================================
# 32. VIEW ALL PRODUCTS
# ==========================================

def user_view_products(request):

    if not check_user(request):
        return redirect('login')

    products = attach_offer_pricing(
        Product.objects.filter(
            is_available=True,
            stock__gt=0,
            shop__approval_status='approved',
            shop__is_blocked=False,
            category__is_active=True
        ).select_related('shop', 'category')
    )

    categories = Category.objects.filter(is_active=True)

    return render(
        request,
        'USER/view_products.html',
        {
            'products': products,
            'categories': categories
        }
    )


# ==========================================
# 33. SEARCH PRODUCTS
# ==========================================

def user_search_products(request):

    if not check_user(request):
        return redirect('login')

    search = request.GET.get('search', '').strip()
    category_id = request.GET.get('category')

    products = attach_offer_pricing(
        Product.objects.filter(
            is_available=True,
            stock__gt=0,
            shop__approval_status='approved',
            shop__is_blocked=False,
            category__is_active=True
        ).select_related('shop', 'category')
    )

    if search:

        products = products.filter(
            Q(product_name__icontains=search)
            | Q(brand__icontains=search)
            | Q(description__icontains=search)
            | Q(category__name__icontains=search)
        )

    if category_id:
        products = products.filter(category_id=category_id)

    products = attach_offer_pricing(products)

    return render(
        request,
        'USER/search_products.html',
        {
            'products': products,
            'categories': Category.objects.filter(is_active=True),
            'search': search,
            'selected_category': category_id
        }
    )


# ==========================================
# 34. VIEW PRODUCT DETAILS AND OFFERS
# ==========================================

def user_view_product(request, id):

    if not check_user(request):
        return redirect('login')

    product = get_object_or_404(
        Product,
        id=id,
        is_available=True,
        shop__approval_status='approved',
        shop__is_blocked=False
    )

    pricing = get_product_pricing(product)

    return render(
        request,
        'USER/product_details.html',
        {
            'product': product,
            'offers': pricing['offers'],
            'discounted_price': pricing['discounted_price'],
            'best_offer': pricing['best_offer'],
            'discount_amount': pricing['discount_amount'],
        }
    )


def user_view_offers(request):

    if not check_user(request):
        return redirect('login')

    now = timezone.now()
    offers = Offer.objects.filter(
        is_active=True,
        start_date__lte=now,
        end_date__gte=now
    ).select_related('category', 'product', 'shop').prefetch_related(
        'categories', 'products', 'shops'
    ).order_by('-created_at')

    return render(
        request,
        'USER/view_offers.html',
        {'offers': offers}
    )


# ==========================================
# 35. IMAGE-BASED PRODUCT SEARCH
# ==========================================

def user_image_search(request):

    if not check_user(request):
        return redirect('login')

    if request.method == 'POST':

        uploaded_image = request.FILES.get('product_image')

        if not uploaded_image:

            messages.error(request, 'Please upload an image.')

            return redirect('user_image_search')

        try:

            from . import ml

            matches = ml.search_similar_products(uploaded_image)

            product_ids = [
                item['product_id'] for item in matches
            ]

            products = Product.objects.filter(
                id__in=product_ids,
                is_available=True,
                stock__gt=0,
                shop__approval_status='approved',
                shop__is_blocked=False
            ).select_related('shop', 'category')

            product_map = {
                product.id: product for product in products
            }

            results = []

            for item in matches:

                product = product_map.get(item['product_id'])

                if product:

                    product.similarity = round(
                        float(item['similarity']) * 100,
                        2
                    )

                    results.append(product)

            return render(
                request,
                'USER/image_search_results.html',
                {
                    'products': results,
                    'uploaded_image': uploaded_image
                }
            )

        except ImportError:

            messages.error(request, 'ML module is not configured.')

        except Exception:

            messages.error(request, 'Image search failed.')

    return render(request, 'USER/image_search.html')


# ==========================================
# 36. SEND PRODUCT ENQUIRY
# ==========================================

def user_send_enquiry(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    product = get_object_or_404(
        Product,
        id=id,
        shop__approval_status='approved',
        shop__is_blocked=False
    )

    if request.method == 'POST':

        subject = request.POST.get('subject', '').strip()
        message = request.POST.get('message', '').strip()

        if subject and message:

            Enquiry.objects.create(
                user=profile,
                shop=product.shop,
                product=product,
                subject=subject,
                message=message
            )

            create_notification(
                product.shop.login,
                'New Product Enquiry',
                profile.name + ' sent an enquiry about ' + product.product_name
            )

            messages.success(request, 'Enquiry sent.')

            return redirect('user_view_product', id=product.id)

        messages.error(request, 'Enter subject and message.')

    return render(
        request,
        'USER/send_enquiry.html',
        {'product': product}
    )


# ==========================================
# 37. VIEW USER ENQUIRIES
# ==========================================

def user_view_enquiries(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    enquiries = Enquiry.objects.filter(
        user=profile
    ).select_related('shop', 'product').order_by('-created_at')

    return render(
        request,
        'USER/view_enquiries.html',
        {'enquiries': enquiries}
    )


# ==========================================
# 38. OPEN CHAT WITH SHOP
# ==========================================

def user_open_chat(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    shop = get_object_or_404(
        ShopRegistration,
        id=id,
        approval_status='approved',
        is_blocked=False
    )

    chat, created = Chat.objects.get_or_create(
        user=profile,
        shop=shop
    )

    return redirect('user_chat', id=chat.id)


# ==========================================
# 39. USER CHAT
# ==========================================

def user_chat(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    chat = get_object_or_404(
        Chat,
        id=id,
        user=profile
    )

    if request.method == 'POST':

        message_text = request.POST.get('message', '').strip()
        attachment = request.FILES.get('attachment')

        if message_text or attachment:

            Message.objects.create(
                chat=chat,
                sender_type='user',
                message=message_text,
                attachment=attachment
            )

            chat.save()

            create_notification(
                chat.shop.login,
                'New Chat Message',
                profile.name + ' sent you a message.'
            )

        return redirect('user_chat', id=chat.id)

    chat.messages.filter(
        sender_type='shop',
        is_read=False
    ).update(is_read=True)

    return render(
        request,
        'USER/chat.html',
        {
            'chat': chat,
            'messages': chat.messages.all()
        }
    )


# ==========================================
# 40. VIEW USER CHATS
# ==========================================

def user_view_chats(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    chats = Chat.objects.filter(
        user=profile
    ).select_related('shop').order_by('-updated_at')

    return render(
        request,
        'USER/view_chats.html',
        {'chats': chats}
    )


# ==========================================
# 41. PLACE ORDER
# ==========================================

def user_place_order(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    product = get_object_or_404(
        Product,
        id=id,
        is_available=True,
        shop__approval_status='approved',
        shop__is_blocked=False
    )

    if not product.shop.online_order_enabled:

        messages.error(request, 'Online ordering is disabled by this shop.')

        return redirect('user_view_product', id=product.id)

    if request.method == 'POST':

        try:

            quantity = int(request.POST.get('quantity', 1))
            address = request.POST.get(
                'delivery_address',
                profile.address
            ).strip()

            payment_method = request.POST.get('payment_method', 'cod')

            if quantity <= 0:
                raise ValueError('Invalid quantity.')

            if not address:
                raise ValueError('Delivery address is required.')

            if payment_method not in ['cod', 'online']:
                raise ValueError('Invalid payment method.')

            with transaction.atomic():

                locked_product = Product.objects.select_for_update().get(
                    id=product.id
                )

                if (
                    not locked_product.is_available
                    or locked_product.stock < quantity
                ):
                    raise ValueError('Insufficient stock.')

                pricing = get_product_pricing(locked_product)
                unit_price = pricing['discounted_price']
                subtotal = unit_price * quantity

                order = Order.objects.create(
                    user=profile,
                    shop=locked_product.shop,
                    order_number='VES-' + uuid.uuid4().hex[:12].upper(),
                    delivery_address=address,
                    total_amount=subtotal,
                    payment_method=payment_method,
                    payment_status='pending',
                    order_status='placed'
                )

                OrderItem.objects.create(
                    order=order,
                    product=locked_product,
                    quantity=quantity,
                    price=unit_price,
                    subtotal=subtotal
                )

                # Stock is NOT deducted here.
                # Stock will be deducted when the shop accepts the order.

                create_notification(
                    locked_product.shop.login,
                    'New Order',
                    'New order received: ' + order.order_number
                )

            if payment_method == 'online':
                messages.info(request, 'Order placed. Please complete your card payment.')
                return redirect('user_card_payment', id=order.id)

            messages.success(request, 'Order placed successfully.')

            return redirect('user_order_history')

        except (ValueError, Product.DoesNotExist) as e:

            messages.error(request, str(e))

    pricing = get_product_pricing(product)

    return render(
        request,
        'USER/place_order.html',
        {
            'product': product,
            'discounted_price': pricing['discounted_price'],
            'best_offer': pricing['best_offer'],
            'discount_amount': pricing['discount_amount'],
        }
    )


# ==========================================
# 41B. DUMMY CARD PAYMENT
# ==========================================

def user_card_payment(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    order = get_object_or_404(
        Order.objects.select_related('shop').prefetch_related('items__product'),
        id=id,
        user=profile
    )

    if order.payment_status == 'paid':
        messages.info(request, 'This order has already been paid.')
        return redirect('user_order_details', id=order.id)

    if request.method == 'POST':

        card_holder = request.POST.get('card_holder', '').strip()
        card_number = request.POST.get('card_number', '').replace(' ', '').strip()
        expiry = request.POST.get('expiry', '').strip()
        cvv = request.POST.get('cvv', '').strip()

        expiry_valid = False
        expiry_error = 'Enter expiry in MM/YY format.'
        if len(expiry) == 5 and expiry[2] == '/':
            mm_str, yy_str = expiry.split('/', 1)
            if mm_str.isdigit() and yy_str.isdigit():
                mm = int(mm_str)
                yy = 2000 + int(yy_str)
                if 1 <= mm <= 12:
                    today = timezone.localdate()
                    if yy > today.year or (yy == today.year and mm >= today.month):
                        expiry_valid = True
                    else:
                        expiry_error = 'Card has expired.'
                else:
                    expiry_error = 'Invalid expiry month (01-12).'

        if not card_holder:
            messages.error(request, 'Enter cardholder name.')
        elif not (card_number.isdigit() and len(card_number) == 16):
            messages.error(request, 'Enter a valid 16-digit card number.')
        elif not expiry_valid:
            messages.error(request, expiry_error)
        elif not (cvv.isdigit() and len(cvv) in (3, 4)):
            messages.error(request, 'Enter a valid 3 or 4 digit CVV.')
        else:
            order.payment_method = 'online'
            order.payment_status = 'paid'
            order.save()

            create_notification(
                order.shop.login,
                'Payment Received',
                'Online payment received for order ' + order.order_number + '.'
            )

            messages.success(
                request,
                'Payment successful! Order ' + order.order_number + ' is now paid.'
            )
            return redirect('user_order_details', id=order.id)

    return render(
        request,
        'USER/card_payment.html',
        {'order': order, 'profile': profile}
    )


# ==========================================
# 42. USER ORDER HISTORY
# ==========================================

def user_order_history(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    orders = Order.objects.filter(
        user=profile
    ).select_related('shop').prefetch_related(
        'items__product'
    ).order_by('-ordered_at')

    return render(
        request,
        'USER/order_history.html',
        {'orders': orders}
    )


# ==========================================
# 43. USER ORDER DETAILS
# ==========================================

def user_order_details(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    order = get_object_or_404(
        Order.objects.prefetch_related('items__product'),
        id=id,
        user=profile
    )

    return render(
        request,
        'USER/order_details.html',
        {'order': order}
    )


# ==========================================
# 44. SUBMIT FEEDBACK
# ==========================================

def user_add_feedback(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    shop = get_object_or_404(
        ShopRegistration,
        id=id,
        approval_status='approved',
        is_blocked=False
    )

    if not Order.objects.filter(
        user=profile,
        shop=shop,
        order_status='delivered'
    ).exists():
        messages.error(request, 'You can only add feedback after a product from this shop is delivered.')
        return redirect('user_view_shop', id=shop.id)

    if request.method == 'POST':

        try:

            rating = int(request.POST.get('rating'))
            comment = request.POST.get('comment', '')

            if rating < 1 or rating > 5:
                raise ValueError

            Feedback.objects.create(
                user=profile,
                shop=shop,
                feedback_type='shop',
                rating=rating,
                comment=comment
            )

            create_notification(
                shop.login,
                'New Feedback',
                profile.name + ' submitted feedback.'
            )

            messages.success(request, 'Feedback submitted.')

            return redirect('user_view_shop', id=shop.id)

        except (ValueError, TypeError):

            messages.error(request, 'Enter a valid rating from 1 to 5.')

    return render(
        request,
        'USER/add_feedback.html',
        {'shop': shop}
    )


# ==========================================
# 44B. ADD ORDER FEEDBACK (DELIVERED ONLY)
# ==========================================

def user_add_order_feedback(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    order = get_object_or_404(Order, id=id, user=profile)

    if order.order_status != 'delivered':
        messages.error(request, 'You can only add feedback after the product is delivered.')
        return redirect('user_order_details', id=order.id)

    if request.method == 'POST':

        try:

            rating = int(request.POST.get('rating'))
            comment = request.POST.get('comment', '').strip()

            if rating < 1 or rating > 5:
                raise ValueError

            Feedback.objects.create(
                user=profile,
                shop=order.shop,
                order=order,
                feedback_type='order',
                rating=rating,
                comment=comment
            )

            create_notification(
                order.shop.login,
                'New Order Feedback',
                profile.name + ' submitted feedback for order ' + order.order_number + '.'
            )

            messages.success(request, 'Order feedback submitted.')

            return redirect('user_view_feedbacks')

        except (ValueError, TypeError):

            messages.error(request, 'Enter a valid rating from 1 to 5.')

    return render(
        request,
        'USER/add_order_feedback.html',
        {'order': order}
    )


# ==========================================
# 44C. ADD ENQUIRY FEEDBACK
# ==========================================

def user_add_enquiry_feedback(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    enquiry = get_object_or_404(Enquiry, id=id, user=profile)

    if request.method == 'POST':

        try:

            rating = int(request.POST.get('rating'))
            comment = request.POST.get('comment', '').strip()

            if rating < 1 or rating > 5:
                raise ValueError

            Feedback.objects.create(
                user=profile,
                shop=enquiry.shop,
                enquiry=enquiry,
                feedback_type='enquiry',
                rating=rating,
                comment=comment
            )

            create_notification(
                enquiry.shop.login,
                'New Enquiry Feedback',
                profile.name + ' submitted feedback for enquiry: ' + enquiry.subject
            )

            messages.success(request, 'Enquiry feedback submitted.')

            return redirect('user_view_feedbacks')

        except (ValueError, TypeError):

            messages.error(request, 'Enter a valid rating from 1 to 5.')

    return render(
        request,
        'USER/add_enquiry_feedback.html',
        {'enquiry': enquiry}
    )


# ==========================================
# 44D. VIEW / EDIT / DELETE USER FEEDBACK
# ==========================================

def user_view_feedbacks(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    feedbacks = Feedback.objects.filter(
        user=profile
    ).select_related('shop', 'order', 'enquiry').order_by('-created_at')

    return render(
        request,
        'USER/view_feedbacks.html',
        {'feedbacks': feedbacks}
    )


def user_edit_feedback(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    feedback = get_object_or_404(Feedback, id=id, user=profile)

    if request.method == 'POST':

        try:

            rating = int(request.POST.get('rating'))
            comment = request.POST.get('comment', '').strip()

            if rating < 1 or rating > 5:
                raise ValueError

            feedback.rating = rating
            feedback.comment = comment
            feedback.save()

            messages.success(request, 'Feedback updated.')

            return redirect('user_view_feedbacks')

        except (ValueError, TypeError):

            messages.error(request, 'Enter a valid rating from 1 to 5.')

    return render(
        request,
        'USER/edit_feedback.html',
        {'feedback': feedback}
    )


def user_delete_feedback(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    if request.method == 'POST':

        feedback = get_object_or_404(Feedback, id=id, user=profile)
        feedback.delete()

        messages.success(request, 'Feedback deleted.')

    return redirect('user_view_feedbacks')


# ==========================================
# 45. REPORT SHOP
# ==========================================

def user_report_shop(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    shop = get_object_or_404(ShopRegistration, id=id)

    if request.method == 'POST':

        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()

        if subject and description:

            Report.objects.create(
                user=profile,
                shop=shop,
                report_type='shop',
                subject=subject,
                description=description
            )

            messages.success(request, 'Shop report submitted.')

            return redirect('user_view_shop', id=shop.id)

        messages.error(request, 'Enter subject and description.')

    return render(
        request,
        'USER/report_shop.html',
        {'shop': shop}
    )


# ==========================================
# 46. REPORT PRODUCT
# ==========================================

def user_report_product(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    product = get_object_or_404(Product, id=id)

    if request.method == 'POST':

        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()

        if subject and description:

            Report.objects.create(
                user=profile,
                shop=product.shop,
                product=product,
                report_type='product',
                subject=subject,
                description=description
            )

            messages.success(request, 'Product report submitted.')

            return redirect('user_view_product', id=product.id)

        messages.error(request, 'Enter subject and description.')

    return render(
        request,
        'USER/report_product.html',
        {'product': product}
    )


# ==========================================
# 46B. REPORT ORDER
# ==========================================

def user_report_order(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    order = get_object_or_404(Order, id=id, user=profile)

    if request.method == 'POST':

        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()

        if subject and description:

            Report.objects.create(
                user=profile,
                shop=order.shop,
                order=order,
                report_type='order',
                subject=subject,
                description=description
            )

            messages.success(request, 'Order report submitted.')

            return redirect('user_view_reports')

        messages.error(request, 'Enter subject and description.')

    return render(
        request,
        'USER/report_order.html',
        {'order': order}
    )


# ==========================================
# 46C. REPORT ENQUIRY
# ==========================================

def user_report_enquiry(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    enquiry = get_object_or_404(Enquiry, id=id, user=profile)

    if request.method == 'POST':

        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()

        if subject and description:

            Report.objects.create(
                user=profile,
                shop=enquiry.shop,
                product=enquiry.product,
                enquiry=enquiry,
                report_type='enquiry',
                subject=subject,
                description=description
            )

            messages.success(request, 'Enquiry report submitted.')

            return redirect('user_view_reports')

        messages.error(request, 'Enter subject and description.')

    return render(
        request,
        'USER/report_enquiry.html',
        {'enquiry': enquiry}
    )


# ==========================================
# 47. VIEW USER REPORTS
# ==========================================

def user_view_reports(request):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    reports = Report.objects.filter(
        user=profile
    ).select_related(
        'shop', 'product', 'order', 'enquiry'
    ).order_by('-created_at')

    return render(
        request,
        'USER/view_reports.html',
        {'reports': reports}
    )


# ==========================================
# 47B. EDIT USER REPORT
# ==========================================

def user_edit_report(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    report = get_object_or_404(Report, id=id, user=profile)

    if request.method == 'POST':

        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()

        if subject and description:

            report.subject = subject
            report.description = description
            report.save()

            messages.success(request, 'Report updated.')

            return redirect('user_view_reports')

        messages.error(request, 'Enter subject and description.')

    return render(
        request,
        'USER/edit_report.html',
        {'report': report}
    )


# ==========================================
# 47C. DELETE USER REPORT
# ==========================================

def user_delete_report(request, id):

    if not check_user(request):
        return redirect('login')

    profile = get_user_profile(request)

    if request.method == 'POST':

        report = get_object_or_404(Report, id=id, user=profile)
        report.delete()

        messages.success(request, 'Report deleted.')

    return redirect('user_view_reports')


# ==========================================
# 48. USER NOTIFICATIONS
# ==========================================

def user_view_notifications(request):

    if not check_user(request):
        return redirect('login')

    user = Login.objects.get(id=request.session['userid'])

    notifications = Notification.objects.filter(
        recipient=user
    ).order_by('-created_at')

    notifications.filter(is_read=False).update(is_read=True)

    return render(
        request,
        'USER/notifications.html',
        {'notifications': notifications}
    )



# ==========================================
# 49. SHOP DASHBOARD
# ==========================================

def shop_home(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    total_sales = Order.objects.filter(
        shop=shop,
        order_status='delivered'
    ).aggregate(
        total=Sum('total_amount')
    )['total'] or 0

    context = {
        'shop': shop,
        'total_products': Product.objects.filter(shop=shop).count(),
        'total_orders': Order.objects.filter(shop=shop).count(),
        'pending_orders': Order.objects.filter(
            shop=shop,
            order_status='placed'
        ).count(),
        'total_enquiries': Enquiry.objects.filter(shop=shop).count(),
        'total_sales': total_sales
    }

    return render(request, 'SHOP/home.html', context)


# ==========================================
# 50. VIEW SHOP PROFILE
# ==========================================

def shop_view_profile(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    return render(
        request,
        'SHOP/view_profile.html',
        {'shop': shop}
    )


# ==========================================
# 51. EDIT SHOP PROFILE
# ==========================================

def shop_edit_profile(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        shop_name = request.POST.get('shop_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()

        if not shop_name or not email:

            messages.error(request, 'Shop name and email are required.')

        elif phone and not is_valid_phone(phone):

            messages.error(request, 'Enter a valid 10-digit phone number.')

        elif ShopRegistration.objects.filter(
            email=email
        ).exclude(id=shop.id).exists():

            messages.error(request, 'Email already exists.')

        else:

            shop.shop_name = shop_name
            shop.owner_name = request.POST.get('owner_name', '')
            shop.email = email
            shop.phone = request.POST.get('phone', '')
            shop.description = request.POST.get('description', '')
            shop.address = request.POST.get('address', '')

            if request.FILES.get('shop_image'):
                shop.shop_image = request.FILES['shop_image']

            shop.save()

            shop.login.email = email
            shop.login.save()

            messages.success(request, 'Shop profile updated.')

            return redirect('shop_view_profile')

    return render(
        request,
        'SHOP/edit_profile.html',
        {'shop': shop}
    )


# ==========================================
# 52. UPDATE SHOP GPS LOCATION
# ==========================================

def shop_update_location(request):

    if not check_shop(request):
        return JsonResponse({'status': 'error'}, status=401)

    if request.method == 'POST':

        try:

            shop = get_shop_profile(request)

            latitude = Decimal(request.POST.get('latitude'))
            longitude = Decimal(request.POST.get('longitude'))

            if not (-90 <= latitude <= 90):
                raise ValueError

            if not (-180 <= longitude <= 180):
                raise ValueError

            shop.latitude = latitude
            shop.longitude = longitude
            shop.save()

            return JsonResponse({
                'status': 'success',
                'message': 'Shop location saved.'
            })

        except (ValueError, TypeError, InvalidOperation):

            return JsonResponse({
                'status': 'error',
                'message': 'Invalid coordinates.'
            }, status=400)

    return JsonResponse({'status': 'error'}, status=405)


# ==========================================
# 53. ENABLE / DISABLE ONLINE ORDERING
# ==========================================

def shop_toggle_online_order(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        shop.online_order_enabled = not shop.online_order_enabled
        shop.save()

        if shop.online_order_enabled:
            messages.success(request, 'Online ordering enabled.')
        else:
            messages.warning(request, 'Online ordering disabled.')

    return redirect('shop_view_profile')


# ==========================================
# 54. VIEW SHOP PRODUCTS
# ==========================================

def shop_view_products(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    products = Product.objects.filter(
        shop=shop
    ).select_related('category').order_by('-created_at')

    return render(
        request,
        'SHOP/view_products.html',
        {'products': products}
    )


# ==========================================
# 55. ADD PRODUCT
# ==========================================

def shop_add_product(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    categories = Category.objects.filter(is_active=True)

    if request.method == 'POST':

        try:

            product_name = request.POST.get('product_name', '').strip()
            price = Decimal(request.POST.get('price'))
            stock = int(request.POST.get('stock'))

            category = get_object_or_404(
                Category,
                id=request.POST.get('category'),
                is_active=True
            )

            product_image = request.FILES.get('product_image')

            if not product_name:
                raise ValueError('Product name is required.')

            if price <= 0 or stock < 0:
                raise ValueError('Price must be positive and stock cannot be negative.')

            if not product_image:
                raise ValueError('Product image is required.')

            Product.objects.create(
                shop=shop,
                category=category,
                product_name=product_name,
                description=request.POST.get('description', ''),
                brand=request.POST.get('brand', ''),
                price=price,
                stock=stock,
                product_image=product_image,
                is_available=stock > 0
            )

            messages.success(request, 'Product added.')

            return redirect('shop_view_products')

        except (ValueError, TypeError, InvalidOperation):

            messages.error(request, 'Enter valid product details.')

    return render(
        request,
        'SHOP/add_product.html',
        {'categories': categories}
    )


# ==========================================
# 56. EDIT PRODUCT
# ==========================================

def shop_edit_product(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    product = get_object_or_404(
        Product,
        id=id,
        shop=shop
    )

    categories = Category.objects.filter(is_active=True)

    if request.method == 'POST':

        try:

            price = Decimal(request.POST.get('price'))
            stock = int(request.POST.get('stock'))

            if price <= 0 or stock < 0:
                raise ValueError

            product.product_name = request.POST.get(
                'product_name', ''
            ).strip()

            product.description = request.POST.get('description', '')
            product.brand = request.POST.get('brand', '')
            product.price = price
            product.stock = stock

            product.category = get_object_or_404(
                Category,
                id=request.POST.get('category'),
                is_active=True
            )

            if request.FILES.get('product_image'):
                product.product_image = request.FILES['product_image']

            product.is_available = (
                request.POST.get('is_available') == 'on'
                and stock > 0
            )

            product.save()

            messages.success(request, 'Product updated.')

            return redirect('shop_view_products')

        except (ValueError, TypeError, InvalidOperation):

            messages.error(request, 'Enter valid product details.')

    return render(
        request,
        'SHOP/edit_product.html',
        {
            'product': product,
            'categories': categories
        }
    )


# ==========================================
# 57. DELETE PRODUCT
# ==========================================

def shop_delete_product(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        product = get_object_or_404(
            Product,
            id=id,
            shop=shop
        )

        if product.order_items.exists():

            product.is_available = False
            product.stock = 0
            product.save()

            messages.warning(
                request,
                'Product has order history. It was marked unavailable.'
            )

        else:

            product.delete()

            messages.success(request, 'Product deleted.')

    return redirect('shop_view_products')


# ==========================================
# 58. UPDATE PRODUCT STOCK
# ==========================================

def shop_update_stock(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        product = get_object_or_404(
            Product,
            id=id,
            shop=shop
        )

        try:

            stock = int(request.POST.get('stock'))

            if stock < 0:
                raise ValueError

            product.stock = stock
            product.is_available = stock > 0
            product.save()

            messages.success(request, 'Stock updated.')

        except (ValueError, TypeError):

            messages.error(request, 'Enter a valid stock quantity.')

    return redirect('shop_view_products')


# ==========================================
# 59. TOGGLE PRODUCT AVAILABILITY
# ==========================================

def shop_toggle_product_availability(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        product = get_object_or_404(
            Product,
            id=id,
            shop=shop
        )

        if product.stock > 0:

            product.is_available = not product.is_available
            product.save()

            messages.success(request, 'Availability updated.')

        else:

            messages.error(request, 'Add stock before enabling availability.')

    return redirect('shop_view_products')


# ==========================================
# 60. VIEW SHOP ENQUIRIES
# ==========================================

def shop_view_enquiries(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    enquiries = Enquiry.objects.filter(
        shop=shop
    ).select_related(
        'user', 'product'
    ).order_by('-created_at')

    return render(
        request,
        'SHOP/view_enquiries.html',
        {'enquiries': enquiries}
    )


# ==========================================
# 61. REPLY TO ENQUIRY
# ==========================================

def shop_reply_enquiry(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    enquiry = get_object_or_404(
        Enquiry,
        id=id,
        shop=shop
    )

    if request.method == 'POST':

        reply = request.POST.get('reply', '').strip()

        if not reply:

            messages.error(request, 'Reply cannot be empty.')

        else:

            enquiry.reply = reply
            enquiry.status = 'replied'
            enquiry.replied_at = timezone.now()
            enquiry.save()

            create_notification(
                enquiry.user.login,
                'Enquiry Reply',
                'The shop replied to your enquiry: ' + enquiry.subject
            )

            messages.success(request, 'Reply sent.')

            return redirect('shop_view_enquiries')

    return render(
        request,
        'SHOP/reply_enquiry.html',
        {'enquiry': enquiry}
    )


# ==========================================
# 62. VIEW SHOP CHATS
# ==========================================

def shop_view_chats(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    chats = Chat.objects.filter(
        shop=shop
    ).select_related('user').order_by('-updated_at')

    return render(
        request,
        'SHOP/view_chats.html',
        {'chats': chats}
    )


# ==========================================
# 63. SHOP CHAT
# ==========================================

def shop_chat(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    chat = get_object_or_404(
        Chat,
        id=id,
        shop=shop
    )

    if request.method == 'POST':

        message_text = request.POST.get('message', '').strip()
        attachment = request.FILES.get('attachment')

        if message_text or attachment:

            Message.objects.create(
                chat=chat,
                sender_type='shop',
                message=message_text,
                attachment=attachment
            )

            chat.save()

            create_notification(
                chat.user.login,
                'New Shop Message',
                shop.shop_name + ' sent you a message.'
            )

        return redirect('shop_chat', id=chat.id)

    chat.messages.filter(
        sender_type='user',
        is_read=False
    ).update(is_read=True)

    return render(
        request,
        'SHOP/chat.html',
        {
            'chat': chat,
            'messages': chat.messages.all()
        }
    )


# ==========================================
# 64. VIEW INCOMING ORDERS
# ==========================================

def shop_view_orders(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    orders = Order.objects.filter(
        shop=shop
    ).select_related(
        'user'
    ).prefetch_related(
        'items__product'
    ).order_by('-ordered_at')

    return render(
        request,
        'SHOP/view_orders.html',
        {'orders': orders}
    )


# ==========================================
# 65. VIEW ORDER DETAILS
# ==========================================

def shop_order_details(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    order = get_object_or_404(
        Order.objects.select_related('user').prefetch_related('items__product'),
        id=id,
        shop=shop
    )

    return render(
        request,
        'SHOP/order_details.html',
        {'order': order}
    )


# ==========================================
# 66. ACCEPT OR REJECT ORDER
# ==========================================

def shop_process_order(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        action = request.POST.get('action')

        try:

            with transaction.atomic():

                order = get_object_or_404(
                    Order.objects.select_for_update(),
                    id=id,
                    shop=shop
                )

                if order.order_status != 'placed':

                    raise ValueError('This order has already been processed.')

                if action == 'accept':

                    order_items = list(
                        order.items.select_related('product')
                    )

                    locked_products = {}

                    for item in order_items:

                        product = Product.objects.select_for_update().get(
                            id=item.product_id
                        )

                        if (
                            not product.is_available
                            or product.stock < item.quantity
                        ):
                            raise ValueError(
                                'Insufficient stock for ' + product.product_name
                            )

                        locked_products[product.id] = product

                    # Deduct stock only after all items pass validation.
                    for item in order_items:

                        product = locked_products[item.product_id]

                        product.stock -= item.quantity

                        if product.stock == 0:
                            product.is_available = False

                        product.save()

                    order.order_status = 'accepted'
                    order.save()

                    transaction.on_commit(
                        lambda: create_notification(
                            order.user.login,
                            'Order Accepted',
                            'Your order ' + order.order_number + ' was accepted.'
                        )
                    )

                    messages.success(request, 'Order accepted and stock updated.')

                elif action == 'reject':

                    order.order_status = 'rejected'
                    order.save()

                    transaction.on_commit(
                        lambda: create_notification(
                            order.user.login,
                            'Order Rejected',
                            'Your order ' + order.order_number + ' was rejected.'
                        )
                    )

                    messages.warning(request, 'Order rejected.')

                else:

                    raise ValueError('Invalid order action.')

        except ValueError as e:

            messages.error(request, str(e))

    return redirect('shop_view_orders')


# ==========================================
# 67. UPDATE ORDER STATUS
# ==========================================

def shop_update_order_status(request, id):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    if request.method == 'POST':

        new_status = request.POST.get('order_status')

        transitions = {
            'accepted': ['processing'],
            'processing': ['shipped'],
            'shipped': ['delivered']
        }

        try:

            with transaction.atomic():

                order = get_object_or_404(
                    Order.objects.select_for_update(),
                    id=id,
                    shop=shop
                )

                if new_status not in transitions.get(
                    order.order_status, []
                ):

                    raise ValueError('Invalid order status transition.')

                order.order_status = new_status
                order.save()

                transaction.on_commit(
                    lambda: create_notification(
                        order.user.login,
                        'Order Status Updated',
                        'Your order ' + order.order_number +
                        ' is now ' + new_status + '.'
                    )
                )

            messages.success(request, 'Order status updated.')

        except ValueError as e:

            messages.error(request, str(e))

    return redirect('shop_view_orders')


# ==========================================
# 68. DAILY SALES REPORT
# ==========================================

def shop_daily_sales(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)
    today = timezone.localdate()

    orders = Order.objects.filter(
        shop=shop,
        order_status='delivered',
        ordered_at__date=today
    )

    total_sales = orders.aggregate(
        total=Sum('total_amount')
    )['total'] or 0

    return render(
        request,
        'SHOP/daily_sales.html',
        {
            'orders': orders,
            'total_sales': total_sales,
            'total_orders': orders.count(),
            'report_date': today
        }
    )


# ==========================================
# 69. WEEKLY SALES REPORT
# ==========================================

def shop_weekly_sales(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())

    orders = Order.objects.filter(
        shop=shop,
        order_status='delivered',
        ordered_at__date__gte=week_start,
        ordered_at__date__lte=today
    )

    total_sales = orders.aggregate(
        total=Sum('total_amount')
    )['total'] or 0

    return render(
        request,
        'SHOP/weekly_sales.html',
        {
            'orders': orders,
            'total_sales': total_sales,
            'total_orders': orders.count(),
            'week_start': week_start,
            'week_end': today
        }
    )


# ==========================================
# 70. MONTHLY SALES REPORT
# ==========================================

def shop_monthly_sales(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    today = timezone.localdate()
    month_start = today.replace(day=1)

    orders = Order.objects.filter(
        shop=shop,
        order_status='delivered',
        ordered_at__date__gte=month_start,
        ordered_at__date__lte=today
    )

    total_sales = orders.aggregate(
        total=Sum('total_amount')
    )['total'] or 0

    return render(
        request,
        'SHOP/monthly_sales.html',
        {
            'orders': orders,
            'total_sales': total_sales,
            'total_orders': orders.count(),
            'month_start': month_start,
            'month_end': today
        }
    )


# ==========================================
# 71. SHOP NOTIFICATIONS
# ==========================================

def shop_view_notifications(request):

    if not check_shop(request):
        return redirect('login')

    shop = get_shop_profile(request)

    notifications = Notification.objects.filter(
        recipient=shop.login
    ).order_by('-created_at')

    notifications.filter(is_read=False).update(is_read=True)

    return render(
        request,
        'SHOP/notifications.html',
        {'notifications': notifications}
    )
