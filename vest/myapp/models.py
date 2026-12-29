
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, MaxValueValidator


# ==========================================
# LOGIN
# ==========================================

class Login(AbstractUser):

    user_type = models.CharField(max_length=50, blank=True)

    # Do not store actual passwords in this field.
    view_pass = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return self.username


# ==========================================
# USER REGISTRATION
# ==========================================

class UserRegistration(models.Model):

    login = models.OneToOneField(Login, on_delete=models.CASCADE, related_name='user_profile')
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    profile_image = models.ImageField(upload_to='user_profiles/', blank=True, null=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


# ==========================================
# SHOP REGISTRATION
# ==========================================

class ShopRegistration(models.Model):

    login = models.OneToOneField(Login, on_delete=models.CASCADE, related_name='shop_profile')
    shop_name = models.CharField(max_length=150)
    owner_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20)
    description = models.TextField(blank=True)
    address = models.TextField()
    shop_image = models.ImageField(upload_to='shop_images/', blank=True, null=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    approval_status = models.CharField(max_length=20, default='pending')
    is_blocked = models.BooleanField(default=False)
    online_order_enabled = models.BooleanField(default=False)
    registered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.shop_name


# ==========================================
# PRODUCT CATEGORY
# ==========================================

class Category(models.Model):

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


# ==========================================
# PRODUCT
# ==========================================

class Product(models.Model):

    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='products')
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    product_name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    brand = models.CharField(max_length=100, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    stock = models.PositiveIntegerField(default=0)
    product_image = models.ImageField(upload_to='products/')
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.product_name


# ==========================================
# OFFERS AND DISCOUNTS
# ==========================================

class Offer(models.Model):

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='offers', null=True, blank=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='offers', null=True, blank=True)
    categories = models.ManyToManyField(Category, related_name='multi_offers', blank=True)
    products = models.ManyToManyField(Product, related_name='multi_offers', blank=True)
    apply_to_all_products = models.BooleanField(default=False)
    apply_to_all_categories = models.BooleanField(default=False)
    apply_to_all_shops = models.BooleanField(default=False)
    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='offers', null=True, blank=True)
    shops = models.ManyToManyField(ShopRegistration, related_name='multi_offers', blank=True)
    discount_type = models.CharField(max_length=20)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


# ==========================================
# PRODUCT ENQUIRY
# ==========================================

class Enquiry(models.Model):

    user = models.ForeignKey(UserRegistration, on_delete=models.CASCADE, related_name='enquiries')
    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='enquiries')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name='enquiries')
    subject = models.CharField(max_length=200)
    message = models.TextField()
    reply = models.TextField(blank=True)
    status = models.CharField(max_length=20, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    replied_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.subject


# ==========================================
# CHAT
# ==========================================

class Chat(models.Model):

    user = models.ForeignKey(UserRegistration, on_delete=models.CASCADE, related_name='chats')
    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='chats')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'shop')

    def __str__(self):
        return f'{self.user.name} - {self.shop.shop_name}'


# ==========================================
# CHAT MESSAGES
# ==========================================

class Message(models.Model):

    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='messages')
    sender_type = models.CharField(max_length=10)
    message = models.TextField()
    attachment = models.FileField(upload_to='chat_attachments/', blank=True, null=True)
    is_read = models.BooleanField(default=False)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sent_at']

    def __str__(self):
        return f'{self.sender_type} - {self.chat_id}'


# ==========================================
# ORDER
# ==========================================

class Order(models.Model):

    STATUS_CHOICES = [
        ('placed', 'Placed'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
        ('processing', 'Processing'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]

    PAYMENT_CHOICES = [
        ('cod', 'Cash on Delivery'),
        ('online', 'Online Payment'),
    ]

    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(UserRegistration, on_delete=models.CASCADE, related_name='orders')
    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='orders')
    order_number = models.CharField(max_length=50, unique=True)
    delivery_address = models.TextField()
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='cod')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    order_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='placed')
    ordered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.order_number


# ==========================================
# ORDER ITEMS
# ==========================================

class OrderItem(models.Model):

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='order_items')
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f'{self.product.product_name} - {self.quantity}'


# ==========================================
# FEEDBACK
# ==========================================

class Feedback(models.Model):

    user = models.ForeignKey(UserRegistration, on_delete=models.CASCADE, related_name='feedbacks')
    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='feedbacks')
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='feedbacks', null=True, blank=True)
    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name='feedbacks', null=True, blank=True)
    feedback_type = models.CharField(max_length=20, default='shop')
    rating = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.name} - {self.shop.shop_name}'


# ==========================================
# USER REPORTS
# ==========================================

class Report(models.Model):

    user = models.ForeignKey(UserRegistration, on_delete=models.CASCADE, related_name='reports')
    shop = models.ForeignKey(ShopRegistration, on_delete=models.CASCADE, related_name='reports', null=True, blank=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reports', null=True, blank=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='reports', null=True, blank=True)
    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name='reports', null=True, blank=True)
    report_type = models.CharField(max_length=20)
    subject = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, default='pending')
    admin_remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.subject


# ==========================================
# NOTIFICATION
# ==========================================

class Notification(models.Model):

    recipient = models.ForeignKey(Login, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title