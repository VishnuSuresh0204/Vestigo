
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
    approval_status = models.CharField(max_length=20,  default='pending')
    is_blocked = models.BooleanField(default=False)
    online_order_enabled = models.BooleanField(default=False)
    registered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.shop_name
