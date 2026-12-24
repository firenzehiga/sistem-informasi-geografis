import math
import random
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from petaindonesia.models import KategoriUmkm, Kecamatan, Umkm

DEPOK_REGENCY_ID = 3276
DEFAULT_XLSX = Path(settings.BASE_DIR).parent / 'UMKM_CoffeeShop_Depok.xlsx'

CLUSTER_LABELS = {
    0: 'Unggulan & Strategis',
    1: 'Lingkungan Populer',
    2: 'Prioritas Peningkatan Kualitas',
}

KATEGORI_NORMALIZE = {
    'frenchise lannya': 'Independen / Lainnya',
    'franchise lainnya': 'Independen / Lainnya',
    'point coffee (indo mart)': 'Point Coffee (Indomaret)',
    'beanspot (alfa mart)': 'BeanSpot (Alfamart)',
    'family mart coffee': 'FamilyMart Coffee',
}


def _read_xlsx_rows(xlsx_path: Path) -> tuple[list[str], list[list[str]]]:
    """Membaca sheet pertama berkas .xlsx memakai stdlib Python (tanpa dependency eksternal)."""
    ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(xlsx_path) as zf:
        shared_strings = []
        if 'xl/sharedStrings.xml' in zf.namelist():
            ss_root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
            for si in ss_root.findall('m:si', ns):
                shared_strings.append(''.join(t.text or '' for t in si.findall('.//m:t', ns)))

        sheet_root = ET.fromstring(zf.read('xl/worksheets/sheet1.xml'))
        raw_rows = []
        for row_el in sheet_root.findall('.//m:sheetData/m:row', ns):
            cells: dict[int, str] = {}
            for c_el in row_el.findall('m:c', ns):
                col_letters = re.sub(r'[0-9]+', '', c_el.attrib.get('r', ''))
                col_idx = 0
                for ch in col_letters:
                    col_idx = col_idx * 26 + (ord(ch) - ord('A') + 1)
                col_idx -= 1

                cell_type = c_el.attrib.get('t')
                v_el = c_el.find('m:v', ns)
                if cell_type == 's' and v_el is not None:
                    val = shared_strings[int(v_el.text)]
                elif cell_type == 'inlineStr':
                    is_el = c_el.find('m:is', ns)
                    val = ''.join(x.text or '' for x in is_el.findall('.//m:t', ns)) if is_el is not None else ''
                elif v_el is not None:
                    val = v_el.text or ''
                else:
                    val = ''
                cells[col_idx] = val

            if cells:
                max_col = max(cells.keys())
                raw_rows.append([cells.get(i, '') for i in range(max_col + 1)])

    if not raw_rows:
        raise CommandError(f'Berkas {xlsx_path} kosong.')
    headers = raw_rows[0]
    data = [r + [''] * max(0, len(headers) - len(r)) for r in raw_rows[1:]]
    return headers, data


def _clean_coord_pair(raw_lat: str, raw_lng: str) -> tuple[float | None, float | None, list[str]]:
    """Membersihkan format koordinat mentah hasil input Google Form."""
    notes: list[str] = []
    s_lat = str(raw_lat).strip()
    s_lng = str(raw_lng).strip()

    # Kasus khusus terpotong di koma: "-6.3951508,106" & "7995899,44"
    if re.match(r'^-?\d+\.\d+,\s*106$', s_lat) and re.match(r'^\d+,\d+$', s_lng):
        notes.append('split_comma_repaired')
        return float(s_lat.split(',')[0]), float('106.' + s_lng.split(',')[0]), notes

    def _parse_single(s: str) -> float | None:
        cleaned = s.replace(' ', '')
        cleaned = re.sub(r'^--+', '-', cleaned)
        cleaned = re.sub(r',\d+z$', '', cleaned, flags=re.I)
        cleaned = cleaned.rstrip(',')
        if re.match(r'^-?\d+\.\d+,\d+$', cleaned):
            cleaned = cleaned.split(',')[0]
        if '.' not in cleaned and cleaned.count(',') == 1:
            cleaned = cleaned.replace(',', '.')
        try:
            return float(cleaned)
        except ValueError:
            return None

    lat = _parse_single(s_lat)
    lng = _parse_single(s_lng)
    if lat is None or lng is None:
        return None, None, ['unparseable']

    # Kasus titik desimal hilang: -64039522.0 -> -6.4039522
    if -70_000_000 <= lat <= -60_000_000:
        lat = lat / 10_000_000.0
        notes.append('missing_decimal_fixed')

    # Kasus tertukar lat & lng
    if 95.0 <= abs(lat) <= 145.0 and abs(lng) <= 12.0:
        lat, lng = lng, lat
        notes.append('swapped_fixed')

    # Kasus tanda minus keliru pada longitude Indonesia (-106.xx -> +106.xx)
    if -110.0 <= lng <= -105.0:
        lng = abs(lng)
        notes.append('neg_lng_fixed')

    # Kasus lupa tanda minus pada latitude Jawa Barat (+6.xx -> -6.xx)
    if 5.5 <= lat <= 7.5 and 106.0 <= lng <= 107.5:
        lat = -lat
        notes.append('pos_lat_fixed')

    return lat, lng, notes


def _parse_rating(raw: str) -> float | None:
    m = re.search(r'\d+(?:[.,]\d+)?', str(raw).strip())
    if not m:
        return None
    val = float(m.group(0).replace(',', '.'))
    if val <= 0 or val > 5.0:
        return None
    return round(val, 2)


def _parse_review(raw: str) -> int:
    s = re.sub(r'\.0$', '', str(raw).strip())
    digits = re.sub(r'[^0-9]', '', s)
    return int(digits) if digits else 0


def _encode_harga(raw: str) -> int:
    s = str(raw).lower()
    if '< rp. 15' in s or 'ekonomis' in s:
        return 1
    if '15.000' in s or 'terjangkau' in s:
        return 2
    if '25.000' in s or 'menengah' in s:
        return 3
    if '> rp. 50' in s or 'premium' in s:
        return 4
    return 3


def _encode_jalan(raw: str) -> int:
    s = str(raw).lower()
    if 'gang' in s:
        return 1
    if 'lingkungan' in s or 'perumahan' in s or 'swadaya' in s:
        return 2
    if 'lokal' in s or 'kelurahan' in s or 'tohir' in s or 'taufiqurrahman' in s or 'pipa gas' in s or 'amat' in s:
        return 3
    if 'penghubung' in s or 'raden saleh' in s or 'sentosa' in s or 'gandul' in s or 'dimun' in s or 'ksu' in s or 'abdul gani' in s or 'krukut' in s or 'bandung' in s:
        return 4
    if 'dalam gedung' in s or 'mall' in s or 'fakultas' in s or 'residence' in s:
        return 6
    if 'utama' in s or 'margonda' in s or 'raya' in s or 'boulevard' in s or 'shila' in s:
        return 5
    return 3


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _sq_dist(a: list[float], b: list[float]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b))


def _kmeans_plus_plus(vectors: list[list[float]], k: int = 3, seed: int = 42, max_iter: int = 100):
    """Implementasi K-Means++ deterministik berbasis pure Python stdlib."""
    rng = random.Random(seed)
    n = len(vectors)
    dim = len(vectors[0])

    # Inisialisasi K-Means++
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


def _silhouette_score(vectors: list[list[float]], labels: list[int], k: int = 3) -> float:
    n = len(vectors)
    by_cluster = {c: [i for i, lbl in enumerate(labels) if lbl == c] for c in range(k)}
    scores = []
    for i in range(n):
        ci = labels[i]
        same = [j for j in by_cluster[ci] if j != i]
        a_i = sum(math.sqrt(_sq_dist(vectors[i], vectors[j])) for j in same) / len(same) if same else 0.0
        b_i = min(
            sum(math.sqrt(_sq_dist(vectors[i], vectors[j])) for j in members) / len(members)
            for c, members in by_cluster.items()
            if c != ci and members
        )
        denom = max(a_i, b_i)
        scores.append((b_i - a_i) / denom if denom > 0 else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


class Command(BaseCommand):
    help = (
        'Membersihkan UMKM_CoffeeShop_Depok.xlsx, memvalidasi lokasi terhadap 11 poligon '
        'PostGIS Kota Depok, menghitung klaster K-Means (k=3) dengan Bayesian Weighted Rating '
        'dan log1p(jml_review), lalu mengimpor ke tabel kategori_umkm & umkm.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            dest='xlsx_file',
            default=str(DEFAULT_XLSX),
            help='Path ke berkas UMKM_CoffeeShop_Depok.xlsx.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Hanya jalankan cleaning & K-Means tanpa menyimpan ke database.',
        )

    def handle(self, *args, **options):
        xlsx_path = Path(options['xlsx_file'])
        if not xlsx_path.is_file():
            raise CommandError(f'Berkas Excel tidak ditemukan: {xlsx_path}')

        depok_kecs = list(
            Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID, batas_wilayah__isnull=False).order_by('id')
        )
        if len(depok_kecs) != 11:
            raise CommandError(
                f'Poligon PostGIS Kota Depok belum lengkap ({len(depok_kecs)}/11). '
                'Jalankan manage.py populate_kecamatan_geom --wilayah depok terlebih dahulu.'
            )

        _, raw_rows = _read_xlsx_rows(xlsx_path)

        # Tahap 1: Cleaning & Validasi Spasial PostGIS (Point-in-Polygon)
        cleaned_records = []
        dropped = Counter()
        dropped_samples = []
        coord_repairs = Counter()

        for row_num, r in enumerate(raw_rows, start=2):
            nama = str(r[2]).strip()
            if not nama or nama == '-':
                dropped['nama_kosong_atau_strip'] += 1
                dropped_samples.append((row_num, nama or '(kosong)', 'nama_kosong_atau_strip'))
                continue

            lat, lng, notes = _clean_coord_pair(r[5], r[6])
            for note in notes:
                if note != 'unparseable':
                    coord_repairs[note] += 1
            if lat is None or lng is None:
                dropped['koordinat_tidak_valid'] += 1
                dropped_samples.append((row_num, nama, 'koordinat_tidak_valid'))
                continue

            pt = Point(lng, lat, srid=4326)
            kec = next((k for k in depok_kecs if k.batas_wilayah.contains(pt)), None)
            if kec is None:
                dropped['di_luar_poligon_depok'] += 1
                dropped_samples.append((row_num, nama, f'di_luar_depok ({lat:.5f}, {lng:.5f})'))
                continue

            rating = _parse_rating(r[7])
            jml_review = _parse_review(r[8])
            raw_kat = str(r[3]).strip() or 'Independen / Lainnya'
            kat_name = KATEGORI_NORMALIZE.get(raw_kat.lower(), raw_kat)[:45]
            harga = _encode_harga(r[9])
            jalan = _encode_jalan(r[10])

            # Deduplikasi: nama mirip + jarak < 35 meter
            norm_name = re.sub(r'[^a-z0-9]', '', nama.lower())
            is_dup = False
            for existing in cleaned_records:
                same_name = existing['norm_name'] == norm_name
                dist_m = _haversine_m(lat, lng, existing['latitude'], existing['longitude'])
                if (same_name and dist_m < 100.0) or dist_m < 12.0:
                    # Simpan baris dengan jumlah review lebih tinggi jika duplikat
                    if jml_review > existing['jml_review']:
                        existing.update(
                            nama=nama[:100],
                            rating=rating if rating is not None else existing['rating'],
                            jml_review=jml_review,
                            kategori_harga=harga,
                            lokasi_jalan=jalan,
                        )
                    is_dup = True
                    break

            if is_dup:
                dropped['duplikat_lokasi'] += 1
                dropped_samples.append((row_num, nama, 'duplikat_lokasi'))
                continue

            cleaned_records.append(
                {
                    'row_num': row_num,
                    'nama': nama[:100],
                    'norm_name': norm_name,
                    'kategori_nama': kat_name,
                    'kecamatan': kec,
                    'latitude': round(lat, 6),
                    'longitude': round(lng, 6),
                    'rating': rating,
                    'jml_review': jml_review,
                    'kategori_harga': harga,
                    'lokasi_jalan': jalan,
                }
            )

        if not cleaned_records:
            raise CommandError('Tidak ada baris valid tersisa setelah pembersihan.')

        # Imputasi rating kosong/outlier (10.0) dengan median rating valid Depok
        valid_ratings = [rec['rating'] for rec in cleaned_records if rec['rating'] is not None]
        rating_mean = statistics.mean(valid_ratings)
        rating_median = statistics.median(valid_ratings)
        imputed_rating_count = 0
        for rec in cleaned_records:
            if rec['rating'] is None:
                rec['rating'] = round(rating_median, 2)
                imputed_rating_count += 1

        # Tahap 2: Feature Engineering (Bayesian Weighted Rating + IQR Winsorization + log1p(jml_review))
        reviews_sorted = sorted(rec['jml_review'] for rec in cleaned_records)
        q1_review = statistics.quantiles(reviews_sorted, n=4)[0]  # m = Q1
        C = rating_mean
        m = q1_review

        for rec in cleaned_records:
            v = rec['jml_review']
            R = rec['rating']
            rec['weighted_rating'] = (v / (v + m)) * R + (m / (v + m)) * C
            rec['log_review'] = math.log1p(v)

        # IQR Winsorization pada weighted_rating agar outlier ekstrem (rating < 2.5) tidak menyedot 1 klaster sendiri
        wr_sorted = sorted(rec['weighted_rating'] for rec in cleaned_records)
        wr_q1, _, wr_q3 = statistics.quantiles(wr_sorted, n=4)
        wr_iqr = wr_q3 - wr_q1
        wr_lower = wr_q1 - 1.5 * wr_iqr
        wr_upper = wr_q3 + 1.5 * wr_iqr

        raw_features = []
        winsorized_count = 0
        for rec in cleaned_records:
            wr_w = min(max(rec['weighted_rating'], wr_lower), wr_upper)
            if wr_w != rec['weighted_rating']:
                winsorized_count += 1
            rec['weighted_rating_w'] = wr_w
            raw_features.append(
                [
                    wr_w,
                    rec['log_review'],
                    float(rec['kategori_harga']),
                    float(rec['lokasi_jalan']),
                ]
            )

        # Tahap 3: Standarisasi Z-Score
        feat_names = ['weighted_rating', 'log1p_review', 'kategori_harga', 'lokasi_jalan']
        means = [statistics.mean(f[d] for f in raw_features) for d in range(4)]
        stds = [statistics.pstdev(f[d] for f in raw_features) or 1.0 for d in range(4)]
        z_vectors = [[(f[d] - means[d]) / stds[d] for d in range(4)] for f in raw_features]

        # Tahap 4: K-Means++ (k=3, seed=42) + Evaluasi
        raw_labels, raw_centroids, wcss, n_iter = _kmeans_plus_plus(z_vectors, k=3, seed=42)
        sil_score = _silhouette_score(z_vectors, raw_labels, k=3)

        # Urutkan klaster secara deterministik:
        # Klaster 0 (Unggulan & Strategis) memiliki skor tertinggi pada (z_weighted_rating + z_log_review + 0.5*z_jalan)
        cluster_rank = sorted(
            range(3),
            key=lambda c: raw_centroids[c][0] + raw_centroids[c][1] + 0.5 * raw_centroids[c][3],
            reverse=True,
        )
        remap = {old_c: new_c for new_c, old_c in enumerate(cluster_rank)}
        final_centroids = [raw_centroids[old_c] for old_c in cluster_rank]

        for rec, raw_c, z_vec in zip(cleaned_records, raw_labels, z_vectors):
            c_idx = remap[raw_c]
            rec['klaster'] = c_idx
            rec['label_klaster'] = CLUSTER_LABELS[c_idx]
            rec['z_vec'] = z_vec

        # Cetak Ringkasan Audit & Parameter ML Lengkap
        self.stdout.write(self.style.MIGRATE_HEADING('=== RINGKASAN CLEANING & SPATIAL JOIN ==='))
        self.stdout.write(f'Total baris mentah Excel     : {len(raw_rows)}')
        self.stdout.write(f'Lolos bersih & dalam Depok   : {len(cleaned_records)}')
        self.stdout.write(f'Rating diimputasi (median)   : {imputed_rating_count} (median={rating_median:.2f})')
        self.stdout.write(f'Perbaikan format koordinat   : {dict(coord_repairs)}')
        self.stdout.write(f'Total baris di-drop          : {sum(dropped.values())} -> {dict(dropped)}')

        self.stdout.write(self.style.MIGRATE_HEADING('\n=== PARAMETER FEATURE ENGINEERING & K-MEANS (k=3) ==='))
        self.stdout.write(f'Bayesian Rating C (mean)     : {C:.4f}')
        self.stdout.write(f'Bayesian Threshold m (Q1)    : {m:.2f} review')
        self.stdout.write(
            f'IQR Winsorize WR             : Q1={wr_q1:.4f}, Q3={wr_q3:.4f}, IQR={wr_iqr:.4f}, '
            f'bounds=[{wr_lower:.4f}, {wr_upper:.4f}], clipped={winsorized_count} baris'
        )
        for d, name in enumerate(feat_names):
            self.stdout.write(f'Z-Score {name:16s} : mean={means[d]:.4f}, std={stds[d]:.4f}')
        self.stdout.write(f'Konvergensi K-Means++        : {n_iter} iterasi (seed=42)')
        self.stdout.write(f'WCSS (Inertia)               : {wcss:.4f}')
        self.stdout.write(f'Silhouette Score             : {sil_score:.4f}')

        self.stdout.write(self.style.MIGRATE_HEADING('\n=== PROFIL HASIL 3 KLASTER ==='))
        for c_idx in range(3):
            members = [r for r in cleaned_records if r['klaster'] == c_idx]
            avg_r = statistics.mean(x['rating'] for x in members)
            avg_wr = statistics.mean(x['weighted_rating'] for x in members)
            avg_rev = statistics.mean(x['jml_review'] for x in members)
            med_rev = statistics.median(x['jml_review'] for x in members)
            avg_h = statistics.mean(x['kategori_harga'] for x in members)
            avg_j = statistics.mean(x['lokasi_jalan'] for x in members)
            cen = ', '.join(f'{v:+.3f}' for v in final_centroids[c_idx])
            self.stdout.write(
                f'Klaster {c_idx} ({CLUSTER_LABELS[c_idx]}): n={len(members)} | '
                f'rating={avg_r:.2f} (WR={avg_wr:.3f}) | review_avg={avg_rev:.1f} (med={med_rev:.0f}) | '
                f'harga={avg_h:.2f} | jalan={avg_j:.2f} | centroid_z=[{cen}]'
            )

        self.stdout.write(self.style.MIGRATE_HEADING('\n=== DISTRIBUSI PER KECAMATAN DEPOK ==='))
        kec_counts = Counter(r['kecamatan'].name for r in cleaned_records)
        for k in depok_kecs:
            self.stdout.write(f'  {k.id} {k.name:14s}: {kec_counts.get(k.name, 0)}')

        # Cek contoh kasus nyata untuk bahan catatan vault
        self.stdout.write(self.style.MIGRATE_HEADING('\n=== CONTOH STUDI KASUS (KOPIDAW / BAKALKOPI / KOPI NAKO / TRINITY) ==='))
        targets = ('kopidaw', 'bakalkopi', 'kopi nako', 'trinity', 'habasa')
        for rec in cleaned_records:
            if any(t in rec['nama'].lower() for t in targets):
                z_str = ', '.join(f'{v:+.3f}' for v in rec['z_vec'])
                self.stdout.write(
                    f"  {rec['nama']} ({rec['kecamatan'].name}): R={rec['rating']}, v={rec['jml_review']}, "
                    f"WR={rec['weighted_rating']:.4f}, ln(1+v)={rec['log_review']:.4f}, "
                    f"harga={rec['kategori_harga']}, jalan={rec['lokasi_jalan']} -> "
                    f"z=[{z_str}] -> Klaster {rec['klaster']} ({rec['label_klaster']})"
                )

        if options['dry_run']:
            self.stdout.write(self.style.WARNING('\n[DRY-RUN] Tidak ada perubahan ditulis ke database.'))
            return

        # Tahap 5: Simpan ke PostgreSQL/PostGIS secara atomik (idempotent)
        with transaction.atomic():
            Umkm.objects.all().delete()
            KategoriUmkm.objects.all().delete()

            kat_names = sorted({rec['kategori_nama'] for rec in cleaned_records})
            kat_map = {}
            for kname in kat_names:
                obj = KategoriUmkm.objects.create(nama=kname)
                kat_map[kname] = obj

            umkm_objs = [
                Umkm(
                    nama=rec['nama'],
                    latitude=rec['latitude'],
                    longitude=rec['longitude'],
                    rating=rec['rating'],
                    jml_review=rec['jml_review'],
                    kecamatan=rec['kecamatan'],
                    kategori_umkm=kat_map[rec['kategori_nama']],
                    kategori_harga=rec['kategori_harga'],
                    lokasi_jalan=rec['lokasi_jalan'],
                    klaster=rec['klaster'],
                    label_klaster=rec['label_klaster'],
                    lokasi_geometry=Point(rec['longitude'], rec['latitude'], srid=4326),
                )
                for rec in cleaned_records
            ]
            Umkm.objects.bulk_create(umkm_objs)

        self.stdout.write(
            self.style.SUCCESS(
                f'\nBerhasil mengimpor {len(kat_map)} kategori UMKM dan {len(umkm_objs)} data UMKM '
                f'berklaster K-Means ke PostgreSQL/PostGIS (dbwebgis).'
            )
        )
