import io
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from myapp.models import Category, Login, Product, ShopRegistration


CATEGORY_DEFAULT_PRICES = {
    'Apparel': Decimal('799.00'),
    'Footwear': Decimal('1499.00'),
    'Accessories': Decimal('599.00'),
    'Personal Care': Decimal('449.00'),
    'Free Items': Decimal('199.00'),
    'Sporting Goods': Decimal('1299.00'),
    'Home': Decimal('899.00'),
}


class Command(BaseCommand):
    help = 'Import fashion products from Hugging Face dataset HEBA2002/fashion-product-images-small'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dataset',
            type=str,
            default='HEBA2002/fashion-product-images-small',
            help='Hugging Face dataset repository ID',
        )
        parser.add_argument(
            '--split',
            type=str,
            default='train',
            help='Dataset split to import',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=50,
            help='Maximum number of products to import',
        )
        parser.add_argument(
            '--shop-id',
            type=int,
            default=None,
            help='Optional ShopRegistration ID to assign imported products to',
        )

    def _get_or_create_shop(self, shop_id):
        if shop_id is not None:
            shop = ShopRegistration.objects.filter(id=shop_id).first()
            if not shop:
                raise CommandError(f'ShopRegistration with id={shop_id} does not exist.')
            return shop

        shop = ShopRegistration.objects.filter(login__username='vestigo_fashion_hub').first()
        if shop:
            return shop

        with transaction.atomic():
            login_obj, created = Login.objects.get_or_create(
                username='vestigo_fashion_hub',
                defaults={
                    'email': 'fashionhub@vestigo.local',
                    'user_type': 'Shop',
                    'view_pass': 'VestigoShop@123',
                    'is_active': True,
                },
            )
            if created:
                login_obj.set_password('VestigoShop@123')
                login_obj.save()

            shop = ShopRegistration.objects.create(
                login=login_obj,
                shop_name='Vestigo Fashion Hub',
                owner_name='Vestigo Curator',
                email='fashionhub@vestigo.local',
                phone='9000000000',
                description='Curated fashion catalog imported from Hugging Face fashion-product-images-small.',
                address='Vestigo Central Fashion Store',
                latitude=Decimal('10.0159000'),
                longitude=Decimal('76.3419000'),
                approval_status='approved',
                is_blocked=False,
                online_order_enabled=True,
            )
        return shop

    def handle(self, *args, **options):
        try:
            from datasets import load_dataset
        except ImportError as exc:
            raise CommandError('The "datasets" package is required. Install it with: pip install datasets') from exc

        dataset_id = options['dataset']
        split = options['split']
        limit = options['limit']
        shop = self._get_or_create_shop(options['shop_id'])

        self.stdout.write(f'Streaming {dataset_id} ({split}) up to {limit} items...')
        ds = load_dataset(dataset_id, split=split, streaming=True)

        imported = 0
        skipped = 0

        for idx, item in enumerate(ds):
            if imported >= limit:
                break

            pil_image = item.get('image')
            if pil_image is None:
                skipped += 1
                continue

            item_id = item.get('id') or f'row_{idx}'
            master_cat = (item.get('masterCategory') or 'Fashion').strip()
            sub_cat = (item.get('subCategory') or '').strip()
            article_type = (item.get('articleType') or '').strip()
            base_colour = (item.get('baseColour') or '').strip()
            gender = (item.get('gender') or '').strip()
            season = (item.get('season') or '').strip()
            usage = (item.get('usage') or '').strip()
            year = item.get('year') or ''

            product_name = (
                item.get('productDisplayName')
                or ' '.join(part for part in [gender, base_colour, article_type] if part)
                or f'Fashion Item {item_id}'
            ).strip()[:200]

            if Product.objects.filter(shop=shop, product_name=product_name).exists():
                skipped += 1
                continue

            category, _ = Category.objects.get_or_create(
                name=master_cat[:100],
                defaults={
                    'description': f'{master_cat} fashion products',
                    'is_active': True,
                },
            )

            desc_parts = [
                f'Category: {master_cat}' if master_cat else '',
                f'Sub-category: {sub_cat}' if sub_cat else '',
                f'Type: {article_type}' if article_type else '',
                f'Gender: {gender}' if gender else '',
                f'Color: {base_colour}' if base_colour else '',
                f'Season: {season}' if season else '',
                f'Usage: {usage}' if usage else '',
                f'Year: {year}' if year else '',
            ]
            description = ' | '.join(p for p in desc_parts if p)

            base_price = CATEGORY_DEFAULT_PRICES.get(master_cat, Decimal('699.00'))
            price = base_price + Decimal((idx % 5) * 100)

            buf = io.BytesIO()
            pil_image.convert('RGB').save(buf, format='JPEG', quality=90)
            image_file = ContentFile(buf.getvalue(), name=f'hf_{item_id}.jpg')

            Product.objects.create(
                shop=shop,
                category=category,
                product_name=product_name,
                description=description,
                brand=usage or gender or 'Vestigo Fashion',
                price=price,
                stock=25,
                product_image=image_file,
                is_available=True,
            )
            imported += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Done! Imported {imported} products into "{shop.shop_name}" (skipped {skipped}).'
            )
        )
