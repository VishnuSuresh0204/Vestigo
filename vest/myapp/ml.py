import os
import pickle
from pathlib import Path

import numpy as np
from PIL import Image
from django.conf import settings

from .models import Product


CACHE_DIR = Path(settings.MEDIA_ROOT) / 'ml_cache'
CACHE_FILE = CACHE_DIR / 'product_features.pkl'


def _extract_image_features(pil_image):
    """Extract a normalized multi-cue visual descriptor (color, spatial, edge) from a PIL image."""
    img_rgb = pil_image.convert('RGB').resize((128, 128), Image.Resampling.BILINEAR)
    arr_rgb = np.asarray(img_rgb, dtype=np.float32) / 255.0

    img_hsv = img_rgb.convert('HSV')
    arr_hsv = np.asarray(img_hsv, dtype=np.float32) / 255.0

    # 1. Global HSV histogram (16 + 8 + 8 = 32 dims)
    h_hist, _ = np.histogram(arr_hsv[:, :, 0], bins=16, range=(0.0, 1.0))
    s_hist, _ = np.histogram(arr_hsv[:, :, 1], bins=8, range=(0.0, 1.0))
    v_hist, _ = np.histogram(arr_hsv[:, :, 2], bins=8, range=(0.0, 1.0))
    hsv_hist = np.concatenate([h_hist, s_hist, v_hist]).astype(np.float32)
    hsv_hist /= (np.linalg.norm(hsv_hist) + 1e-8)

    # 2. 4x4 spatial grid mean RGB + HSV (16 * 6 = 96 dims)
    spatial_feats = []
    step = 32
    for r in range(0, 128, step):
        for c in range(0, 128, step):
            patch_rgb = arr_rgb[r:r + step, c:c + step]
            patch_hsv = arr_hsv[r:r + step, c:c + step]
            spatial_feats.extend(patch_rgb.mean(axis=(0, 1)).tolist())
            spatial_feats.extend(patch_hsv.mean(axis=(0, 1)).tolist())
    spatial_vec = np.asarray(spatial_feats, dtype=np.float32)
    spatial_vec /= (np.linalg.norm(spatial_vec) + 1e-8)

    # 3. Center-crop 3x3 RGB (focus on product vs background)
    center = arr_rgb[20:108, 20:108]
    c_feats = []
    c_h, c_w = center.shape[0] // 3, center.shape[1] // 3
    for i in range(3):
        for j in range(3):
            patch = center[i * c_h:(i + 1) * c_h, j * c_w:(j + 1) * c_w]
            c_feats.extend(patch.mean(axis=(0, 1)).tolist())
    center_vec = np.asarray(c_feats, dtype=np.float32)
    center_vec /= (np.linalg.norm(center_vec) + 1e-8)

    # 4. Gradient orientation histogram (8 bins)
    gray = np.asarray(img_rgb.convert('L'), dtype=np.float32) / 255.0
    gx = np.zeros_like(gray)
    gy = np.zeros_like(gray)
    gx[:, 1:-1] = gray[:, 2:] - gray[:, :-2]
    gy[1:-1, :] = gray[2:, :] - gray[:-2, :]
    mag = np.sqrt(gx ** 2 + gy ** 2)
    ang = (np.arctan2(gy, gx) + np.pi) / (2.0 * np.pi)
    edge_hist, _ = np.histogram(ang, bins=8, range=(0.0, 1.0), weights=mag)
    edge_vec = edge_hist.astype(np.float32)
    edge_vec /= (np.linalg.norm(edge_vec) + 1e-8)

    combined = np.concatenate([
        hsv_hist * 1.2,
        spatial_vec * 1.0,
        center_vec * 1.3,
        edge_vec * 0.8,
    ])
    combined /= (np.linalg.norm(combined) + 1e-8)
    return combined


def _load_cache():
    if not CACHE_FILE.exists():
        return {}
    try:
        with open(CACHE_FILE, 'rb') as f:
            data = pickle.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_cache(cache):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with open(CACHE_FILE, 'wb') as f:
            pickle.dump(cache, f)
    except Exception:
        pass


def search_similar_products(uploaded_image, top_k=12):
    """Find visually similar active products for an uploaded query image."""
    if hasattr(uploaded_image, 'seek'):
        uploaded_image.seek(0)

    query_img = Image.open(uploaded_image)
    query_vec = _extract_image_features(query_img)

    products = Product.objects.filter(
        is_available=True,
        stock__gt=0,
        shop__approval_status='approved',
        shop__is_blocked=False,
    ).only('id', 'product_image', 'updated_at')

    cache = _load_cache()
    cache_dirty = False
    matches = []

    for product in products:
        if not product.product_image:
            continue

        img_path = product.product_image.path
        if not os.path.exists(img_path):
            continue

        stamp = product.updated_at.timestamp() if product.updated_at else 0.0
        cached = cache.get(product.id)

        if cached and cached.get('stamp') == stamp and cached.get('path') == img_path:
            prod_vec = cached['vec']
        else:
            try:
                with Image.open(img_path) as p_img:
                    prod_vec = _extract_image_features(p_img)
                cache[product.id] = {'stamp': stamp, 'path': img_path, 'vec': prod_vec}
                cache_dirty = True
            except Exception:
                continue

        sim = float(np.dot(query_vec, prod_vec))
        sim = max(0.0, min(1.0, sim))
        matches.append({'product_id': product.id, 'similarity': sim})

    if cache_dirty:
        _save_cache(cache)

    matches.sort(key=lambda x: x['similarity'], reverse=True)
    return matches[:top_k]
