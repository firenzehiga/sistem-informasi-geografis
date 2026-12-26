"""Utilitas perhitungan klaster K-Means++ (k=3) untuk tabel UMKM Coffee Shop Depok.

Menggunakan 3 fitur segmentasi bisnis yang jelas dan mudah dijelaskan:
1. Rating Google Maps (1.0 - 5.0)
2. Popularitas: ln(1 + jml_review) untuk meredam ketimpangan skala ulasan
3. Skala Harga Menu (1: <Rp15rb, 2: Rp15-25rb, 3: Rp25-50rb, 4: >Rp50rb)

Ketiga fitur distandarisasi dengan Z-Score lalu dikelompokkan memakai K-Means++
deterministik (k=3, seed=42) dan diurutkan otomatis menjadi:
- K0: Kafe Premium (harga >Rp50rb, ulasan paling ramai)
- K1: Kafe Menengah Favorit (harga Rp25-50rb, rating tertinggi)
- K2: Kedai Ekonomis & Rintisan (harga <Rp25rb, ulasan masih rendah)
"""

import math
import random
import statistics

from django.db import transaction

from petaindonesia.models import Umkm

CLUSTER_LABELS = {
    0: 'Kafe Premium',
    1: 'Kafe Menengah Favorit',
    2: 'Kedai Ekonomis & Rintisan',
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


def silhouette_score(vectors: list[list[float]], labels: list[int], k: int = 3) -> float:
    """Hitung rata-rata Silhouette Score untuk mengevaluasi pemisahan klaster."""
    n = len(vectors)
    if n <= k:
        return 0.0
    by_c = {c: [i for i, lbl in enumerate(labels) if lbl == c] for c in range(k)}
    scores = []
    for i in range(n):
        ci = labels[i]
        same = [j for j in by_c[ci] if j != i]
        a_i = sum(math.sqrt(_sq_dist(vectors[i], vectors[j])) for j in same) / len(same) if same else 0.0
        b_i = min(
            sum(math.sqrt(_sq_dist(vectors[i], vectors[j])) for j in members) / len(members)
            for c, members in by_c.items()
            if c != ci and members
        )
        denom = max(a_i, b_i)
        scores.append((b_i - a_i) / denom if denom > 0 else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


def recompute_all_umkm_clusters() -> dict:
    """Hitung ulang segmentasi 3-fitur (Rating, ln(1+Review), Harga) + Z-Score + K-Means++ (k=3)
    untuk seluruh baris di tabel `umkm`, lalu simpan secara atomik ke database."""
    items = list(Umkm.objects.all().order_by('id'))
    n = len(items)
    if n == 0:
        return {'count': 0, 'updated': 0}

    if n < 3:
        for obj in items:
            obj.klaster = 1
            obj.label_klaster = CLUSTER_LABELS[1]
        Umkm.objects.bulk_update(items, ['klaster', 'label_klaster'])
        return {'count': n, 'updated': n}

    raw_features = [
        [
            float(obj.rating if obj.rating is not None else 4.7),
            math.log1p(max(0, int(obj.jml_review or 0))),
            float(int(obj.kategori_harga or 3)),
        ]
        for obj in items
    ]

    means = [statistics.mean(f[d] for f in raw_features) for d in range(3)]
    stds = [statistics.pstdev(f[d] for f in raw_features) or 1.0 for d in range(3)]
    z_vectors = [[(f[d] - means[d]) / stds[d] for d in range(3)] for f in raw_features]

    raw_labels, raw_centroids, wcss, n_iter = kmeans_plus_plus(z_vectors, k=3, seed=42)
    sil = silhouette_score(z_vectors, raw_labels, k=3)

    # Urutkan klaster secara deterministik dari harga & popularitas tertinggi ke terendah:
    # K0 = Kafe Premium, K1 = Kafe Menengah Favorit, K2 = Kedai Ekonomis & Rintisan
    cluster_rank = sorted(
        range(3),
        key=lambda c: 1.2 * raw_centroids[c][2] + 0.8 * raw_centroids[c][1] + 0.5 * raw_centroids[c][0],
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
        'silhouette': round(sil, 4),
        'iterations': n_iter,
    }
