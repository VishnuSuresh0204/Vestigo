import io
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from PIL import Image, ImageDraw

from myapp.models import Category, Login, Product, ShopRegistration, UserRegistration


def _make_product_image(filename, bg_rgb, label):
    """Generate a clean product placeholder image using Pillow."""
    img = Image.new('RGB', (400, 400), bg_rgb)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 380, 380], outline=(255, 255, 255), width=4)
    draw.text((40, 185), label[:28], fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=90)
    return ContentFile(buf.getvalue(), name=filename)


class Command(BaseCommand):
    help = 'Seed 3 users, 3 shops, categories, and detailed sample products'

    def handle(self, *args, **options):
        users_data = [
            {
                'username': 'arjun',
                'name': 'Arjun Menon',
                'email': 'arjun.menon@vestigo.local',
                'phone': '9876543210',
                'address': 'MG Road, Ernakulam, Kochi',
                'latitude': Decimal('9.9816000'),
                'longitude': Decimal('76.2999000'),
            },
            {
                'username': 'sneha',
                'name': 'Sneha Nair',
                'email': 'sneha.nair@vestigo.local',
                'phone': '9876543211',
                'address': 'Panampilly Nagar, Kochi',
                'latitude': Decimal('9.9675000'),
                'longitude': Decimal('76.2960000'),
            },
            {
                'username': 'rahul',
                'name': 'Rahul Verma',
                'email': 'rahul.verma@vestigo.local',
                'phone': '9876543212',
                'address': 'Infopark Road, Kakkanad, Kochi',
                'latitude': Decimal('10.0159000'),
                'longitude': Decimal('76.3419000'),
            },
        ]

        shops_data = [
            {
                'username': 'urban_threads',
                'shop_name': 'Urban Threads Boutique',
                'owner_name': 'Meera Krishnan',
                'email': 'urbanthreads@vestigo.local',
                'phone': '9847011122',
                'address': 'Convent Junction, MG Road, Kochi',
                'description': 'Contemporary casual, ethnic, and formal apparel for men and women.',
                'latitude': Decimal('9.9772000'),
                'longitude': Decimal('76.2825000'),
            },
            {
                'username': 'stride_footwear',
                'shop_name': 'Stride Footwear Studio',
                'owner_name': 'Vikram Raj',
                'email': 'stridefootwear@vestigo.local',
                'phone': '9847022233',
                'address': 'Edappally Toll, Kochi',
                'description': 'Running shoes, formal leather footwear, and everyday sneakers.',
                'latitude': Decimal('10.0261000'),
                'longitude': Decimal('76.3125000'),
            },
            {
                'username': 'aurelia_accessories',
                'shop_name': 'Aurelia Style & Accessories',
                'owner_name': 'Nadia Thomas',
                'email': 'aurelia@vestigo.local',
                'phone': '9847033344',
                'address': 'Vyttila Hub Road, Kochi',
                'description': 'Watches, handbags, belts, sunglasses, and personal care essentials.',
                'latitude': Decimal('9.9682000'),
                'longitude': Decimal('76.3182000'),
            },
        ]

        categories_data = [
            ('Apparel', 'Shirts, T-shirts, kurtas, jackets, and everyday wear.'),
            ('Footwear', 'Sneakers, running shoes, sandals, and formal footwear.'),
            ('Accessories', 'Watches, bags, belts, wallets, and sunglasses.'),
            ('Personal Care', 'Fragrances, grooming kits, and skincare essentials.'),
        ]

        products_data = [
            {
                'shop_username': 'urban_threads',
                'category': 'Apparel',
                'product_name': 'Classic Navy Cotton Polo T-Shirt',
                'brand': 'UrbanWeave',
                'price': Decimal('899.00'),
                'stock': 30,
                'color': (25, 55, 109),
                'description': 'Breathable 100% combed cotton polo T-shirt in deep navy blue for casual and smart-casual wear.',
            },
            {
                'shop_username': 'urban_threads',
                'category': 'Apparel',
                'product_name': 'Olive Slim-Fit Chino Trousers',
                'brand': 'UrbanWeave',
                'price': Decimal('1499.00'),
                'stock': 22,
                'color': (68, 93, 72),
                'description': 'Stretch-cotton slim-fit chinos in olive green with side slant pockets and tailored finish.',
            },
            {
                'shop_username': 'stride_footwear',
                'category': 'Footwear',
                'product_name': 'AeroRun Mesh Running Shoes',
                'brand': 'StridePro',
                'price': Decimal('2499.00'),
                'stock': 18,
                'color': (15, 118, 110),
                'description': 'Lightweight breathable mesh running shoes with cushioned EVA midsole and high-grip outsole.',
            },
            {
                'shop_username': 'stride_footwear',
                'category': 'Footwear',
                'product_name': 'Heritage Tan Leather Loafers',
                'brand': 'StrideClassic',
                'price': Decimal('2999.00'),
                'stock': 14,
                'color': (146, 64, 14),
                'description': 'Hand-finished tan leather slip-on loafers suitable for office and formal occasions.',
            },
            {
                'shop_username': 'aurelia_accessories',
                'category': 'Accessories',
                'product_name': 'Chrono Steel Analog Wristwatch',
                'brand': 'AureliaTime',
                'price': Decimal('3499.00'),
                'stock': 12,
                'color': (30, 41, 59),
                'description': 'Minimalist stainless-steel analog watch with water-resistant case and mineral glass.',
            },
            {
                'shop_username': 'aurelia_accessories',
                'category': 'Personal Care',
                'product_name': 'Cedar & Citrus Eau De Parfum 100ml',
                'brand': 'AureliaScents',
                'price': Decimal('1199.00'),
                'stock': 25,
                'color': (180, 83, 9),
                'description': 'Long-lasting woody citrus fragrance crafted for daily and evening wear.',
            },
        ]

        with transaction.atomic():
            for u in users_data:
                login_obj, created = Login.objects.get_or_create(
                    username=u['username'],
                    defaults={
                        'email': u['email'],
                        'user_type': 'User',
                        'view_pass': 'User@123',
                        'is_active': True,
                    },
                )
                if created:
                    login_obj.set_password('User@123')
                    login_obj.save()

                UserRegistration.objects.get_or_create(
                    login=login_obj,
                    defaults={
                        'name': u['name'],
                        'email': u['email'],
                        'phone': u['phone'],
                        'address': u['address'],
                        'latitude': u['latitude'],
                        'longitude': u['longitude'],
                    },
                )

            shop_map = {}
            for s in shops_data:
                login_obj, created = Login.objects.get_or_create(
                    username=s['username'],
                    defaults={
                        'email': s['email'],
                        'user_type': 'Shop',
                        'view_pass': 'Shop@123',
                        'is_active': True,
                    },
                )
                if created:
                    login_obj.set_password('Shop@123')
                    login_obj.save()

                shop_obj, _ = ShopRegistration.objects.get_or_create(
                    login=login_obj,
                    defaults={
                        'shop_name': s['shop_name'],
                        'owner_name': s['owner_name'],
                        'email': s['email'],
                        'phone': s['phone'],
                        'address': s['address'],
                        'description': s['description'],
                        'latitude': s['latitude'],
                        'longitude': s['longitude'],
                        'approval_status': 'approved',
                        'is_blocked': False,
                        'online_order_enabled': True,
                    },
                )
                shop_map[s['username']] = shop_obj

            cat_map = {}
            for name, desc in categories_data:
                cat_obj, _ = Category.objects.get_or_create(
                    name=name,
                    defaults={'description': desc, 'is_active': True},
                )
                cat_map[name] = cat_obj

            for idx, p in enumerate(products_data, start=1):
                shop_obj = shop_map[p['shop_username']]
                cat_obj = cat_map[p['category']]
                if not Product.objects.filter(shop=shop_obj, product_name=p['product_name']).exists():
                    img_file = _make_product_image(
                        f'sample_product_{idx}.jpg',
                        p['color'],
                        p['product_name'],
                    )
                    Product.objects.create(
                        shop=shop_obj,
                        category=cat_obj,
                        product_name=p['product_name'],
                        description=p['description'],
                        brand=p['brand'],
                        price=p['price'],
                        stock=p['stock'],
                        product_image=img_file,
                        is_available=True,
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded data! Users: {UserRegistration.objects.count()}, '
                f'Shops: {ShopRegistration.objects.count()}, '
                f'Categories: {Category.objects.count()}, '
                f'Products: {Product.objects.count()}'
            )
        )
