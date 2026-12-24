"""Utilitas perhitungan klaster K-Means++ (k=3) untuk tabel UMKM Coffee Shop Depok.

Digunakan bersama oleh perintah import awal dan fitur CRUD langsung di dashboard
agar setiap penambahan, perubahan, atau penghapusan data langsung memperbarui
segmentasi klaster secara deterministik (seed=42).
"""

import math
import random
import statistics

from django.db import transaction

from petaindonesia.models import Umkm

CLUSTER_LABELS = {
    0: 'Unggulan & Strategis',
    1: 'Lingkungan Populer',
    2: 'Prioritas Peningkatan Kualitas',
}


def _sq_dist(a: list[float], b: list[float]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b))


def kmeans_plus_plus(vectors: list[list[float]], k: int = 3, seed: int = 42, max_iter: int = 100):
    """Implementasi K-Means++ deterministik berbasis Python stdlib."""
    rng = random.Random(seed)
    n = len(vectors)
    dim = len(vectors[0])

    centroids = [list(vectors[rng.randrange(n)])]
    while len(centroids) < k:
        dists = [min(_sq_dist(v, c) for c in centroids) for v in vectors]
        total = sum(dists)
        if total == 0:
            centroids.append(list(vectors[rng.randrange(n)]))
            continue
        threshold = rng.uniform(0, total)
        acc = 0.0
        chosen = 0
        for idx, d in enumerate(dists):
            acc += d
            if acc >= threshold:
                chosen = idx
                break
        centroids.append(list(vectors[chosen]))

    labels = [0] * n
    iteration = 0
    for iteration in range(1, max_iter + 1):
        changed = False
        for i, v in enumerate(vectors):
            best_c = min(range(k), key=lambda c: _sq_dist(v, centroids[c]))
            if best_c != labels[i]:
                labels[i] = best_c
                changed = True

        new_centroids = []
        for c in range(k):
            members = [vectors[i] for i, lbl in enumerate(labels) if lbl == c]
            if members:
                new_centroids.append([sum(m[d] for m in members) / len(members) for d in range(dim)])
            else:
                new_centroids.append(list(centroids[c]))

        shift = sum(_sq_dist(centroids[c], new_centroids[c]) for c in range(k))
        centroids = new_centroids
        if not changed or shift < 1e-9:
            break

    wcss = sum(_sq_dist(vectors[i], centroids[labels[i]]) for i in range(n))
    return labels, centroids, wcss, iteration


def recompute_all_umkm_clusters() -> dict:
    """Hitung ulang Bayesian WR + IQR Winsorization + log1p(review) + Z-Score + K-Means++ (k=3)
    untuk seluruh baris di tabel `umkm`, lalu simpan secara atomik ke database."""
    items = list(Umkm.objects.all().order_by('id'))
    n = len(items)
    if n == 0:
        return {'count': 0, 'updated': 0}

    # Jika jumlah data kurang dari 3, tetapkan default klaster 1
    if n < 3:
        for obj in items:
            obj.klaster = 1
            obj.label_klaster = CLUSTER_LABELS[1]
        Umkm.objects.bulk_update(items, ['klaster', 'label_klaster'])
        return {'count': n, 'updated': n}

    ratings = [float(obj.rating if obj.rating is not None else 4.7) for obj in items]
    reviews = [max(0, int(obj.jml_review or 0)) for obj in items]
    hargas = [int(obj.kategori_harga or 3) for obj in items]
    jalans = [int(obj.lokasi_jalan or 3) for obj in items]

    rating_mean = statistics.mean(ratings)
    reviews_sorted = sorted(reviews)
    q1_review = statistics.quantiles(reviews_sorted, n=4)[0]
    C = rating_mean
    m = q1_review

    wrs = []
    log_revs = []
    for R, v in zip(ratings, reviews):
        wr = (v / (v + m)) * R + (m / (v + m)) * C if (v + m) > 0 else C
        wrs.append(wr)
        log_revs.append(math.log1p(v))

    wr_sorted = sorted(wrs)
    wr_q1, _, wr_q3 = statistics.quantiles(wr_sorted, n=4)
    wr_iqr = wr_q3 - wr_q1
    wr_lower = wr_q1 - 1.5 * wr_iqr
    wr_upper = wr_q3 + 1.5 * wr_iqr

    raw_features = [
        [
            min(max(wr, wr_lower), wr_upper),
            lr,
            float(h),
            float(j),
        ]
        for wr, lr, h, j in zip(wrs, log_revs, hargas, jalans)
    ]

    means = [statistics.mean(f[d] for f in raw_features) for d in range(4)]
    stds = [statistics.pstdev(f[d] for f in raw_features) or 1.0 for d in range(4)]
    z_vectors = [[(f[d] - means[d]) / stds[d] for d in range(4)] for f in raw_features]

    raw_labels, raw_centroids, wcss, n_iter = kmeans_plus_plus(z_vectors, k=3, seed=42)

    cluster_rank = sorted(
        range(3),
        key=lambda c: raw_centroids[c][0] + raw_centroids[c][1] + 0.5 * raw_centroids[c][3],
        reverse=True,
    )
    remap = {old_c: new_c for new_c, old_c in enumerate(cluster_rank)}

    changed_objs = []
    for obj, raw_c in zip(items, raw_labels):
        c_idx = remap[raw_c]
        label = CLUSTER_LABELS[c_idx]
        if obj.klaster != c_idx or obj.label_klaster != label:
            obj.klaster = c_idx
            obj.label_klaster = label
            changed_objs.append(obj)

    if changed_objs:
        with transaction.atomic():
            Umkm.objects.bulk_update(changed_objs, ['klaster', 'label_klaster'])

    return {
        'count': n,
        'updated': len(changed_objs),
        'wcss': round(wcss, 2),
        'iterations': n_iter,
    }
