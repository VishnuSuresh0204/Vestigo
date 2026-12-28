import os
import pickle
from pathlib import Path

import numpy as np
from PIL import Image
from django.conf import settings

from .models import Product


CACHE_DIR = Path(settings.MEDIA_ROOT) / 'ml_cache'
CACHE_FILE = CACHE_DIR / 'product_features_resnet50_v1.pkl'

_FEATURE_EXTRACTOR = None
_PREPROCESS = None


def _get_model():
    """Lazily load pretrained ResNet50 backbone for semantic image embeddings."""
    global _FEATURE_EXTRACTOR, _PREPROCESS
    if _FEATURE_EXTRACTOR is not None:
        return _FEATURE_EXTRACTOR, _PREPROCESS

    import torch
    from torchvision.models import ResNet50_Weights, resnet50

    weights = ResNet50_Weights.IMAGENET1K_V2
    model = resnet50(weights=weights)
    # Remove final classification head to get 2048-d semantic embeddings.
    model.fc = torch.nn.Identity()
    model.eval()

    _FEATURE_EXTRACTOR = model
    _PREPROCESS = weights.transforms()
    return _FEATURE_EXTRACTOR, _PREPROCESS


def _extract_color_hist(pil_image):
    """Extract a compact L2-normalized HSV color histogram for tie-breaking."""
    img_hsv = pil_image.convert('RGB').resize((96, 96), Image.Resampling.BILINEAR).convert('HSV')
    arr = np.asarray(img_hsv, dtype=np.float32) / 255.0
    h_hist, _ = np.histogram(arr[:, :, 0], bins=16, range=(0.0, 1.0))
    s_hist, _ = np.histogram(arr[:, :, 1], bins=8, range=(0.0, 1.0))
    v_hist, _ = np.histogram(arr[:, :, 2], bins=8, range=(0.0, 1.0))
    vec = np.concatenate([h_hist, s_hist, v_hist]).astype(np.float32)
    vec /= (np.linalg.norm(vec) + 1e-8)
    return vec


def _extract_image_features(pil_image):
    """Extract combined semantic (ResNet50) and color descriptors from a PIL image."""
    import torch

    model, preprocess = _get_model()
    rgb_img = pil_image.convert('RGB')
    tensor = preprocess(rgb_img).unsqueeze(0)

    with torch.no_grad():
        emb = model(tensor).squeeze(0).cpu().numpy().astype(np.float32)

    emb /= (np.linalg.norm(emb) + 1e-8)
    color_vec = _extract_color_hist(rgb_img)
    return {'emb': emb, 'color': color_vec}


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


def search_similar_products(uploaded_image, top_k=8, min_similarity=0.52):
    """Find semantically and visually similar active products for an uploaded query image."""
    if hasattr(uploaded_image, 'seek'):
        uploaded_image.seek(0)

    query_img = Image.open(uploaded_image)
    query_feats = _extract_image_features(query_img)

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
            prod_feats = cached['feats']
        else:
            try:
                with Image.open(img_path) as p_img:
                    prod_feats = _extract_image_features(p_img)
                cache[product.id] = {'stamp': stamp, 'path': img_path, 'feats': prod_feats}
                cache_dirty = True
            except Exception:
                continue

        sem_sim = float(np.dot(query_feats['emb'], prod_feats['emb']))
        col_sim = float(np.dot(query_feats['color'], prod_feats['color']))
        sim = max(0.0, min(1.0, 0.85 * sem_sim + 0.15 * col_sim))
        matches.append({'product_id': product.id, 'similarity': sim})

    if cache_dirty:
        _save_cache(cache)

    matches.sort(key=lambda x: x['similarity'], reverse=True)
    if not matches:
        return []

    cutoff = max(min_similarity, min(0.62, matches[0]['similarity'] - 0.12))
    filtered = [m for m in matches if m['similarity'] >= cutoff]
    if filtered:
        return filtered[:top_k]
    return [m for m in matches[:3] if m['similarity'] >= 0.42]
