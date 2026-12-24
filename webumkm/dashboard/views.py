import json
import statistics

from django.contrib.gis.geos import Point
from django.db import transaction
from django.db.models import Avg, Count, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from petaindonesia.models import Faskes, JenisFaskes, Kabkota, KategoriUmkm, Kecamatan, Provinsi, Umkm
from .ibu_kota import nama_ibu_kota
from .kmeans_umkm import recompute_all_umkm_clusters

DEPOK_REGENCY_ID = 3276

HARGA_LABELS = {
    1: 'Ekonomis (< Rp15rb)',
    2: 'Terjangkau (Rp15-25rb)',
    3: 'Menengah Atas (Rp25-50rb)',
    4: 'Premium (> Rp50rb)',
}

JALAN_LABELS = {
    1: 'Gang',
    2: 'Jalan Lingkungan',
    3: 'Jalan Lokal',
    4: 'Jalan Penghubung',
    5: 'Jalan Raya Utama',
    6: 'Dalam Gedung / Mall',
}

CLUSTER_META = {
    0: 'Unggulan & Strategis',
    1: 'Lingkungan Populer',
    2: 'Prioritas Peningkatan Kualitas',
}

KELAS_FASKES_CHOICES = ['Kelas A', 'Kelas B', 'Kelas C', 'Kelas D', 'FKTP']
KEPEMILIKAN_CHOICES = ['Pemerintah', 'Swasta']


def _depok_kecamatan_list():
    qs = (
        Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID)
        .annotate(
            umkm_count=Count('umkm', distinct=True),
            faskes_count=Count('faskes', distinct=True),
        )
        .order_by('name')
    )
    return [
        {
            'id': k.id,
            'name': k.name,
            'latitude': k.latitude,
            'longitude': k.longitude,
            'umkm_count': k.umkm_count,
            'faskes_count': k.faskes_count,
        }
        for k in qs
    ]


def _base_stats():
    return {
        'total_provinsi': Provinsi.objects.count(),
        'total_kabkota': Kabkota.objects.count(),
        'total_kecamatan': Kecamatan.objects.count(),
        'total_kecamatan_depok': Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID).count(),
        'total_kecamatan_depok_geom': Kecamatan.objects.filter(
            regency_id=DEPOK_REGENCY_ID,
            batas_wilayah__isnull=False,
        ).count(),
        'total_umkm': Umkm.objects.count(),
        'total_kategori_umkm': KategoriUmkm.objects.count(),
        'total_faskes': Faskes.objects.count(),
        'total_jenis_faskes': JenisFaskes.objects.count(),
    }


def overview(request):
    """Dashboard Utama Terpadu: Analisis UMKM Coffee Shop Depok (Filter -> KPI -> Peta Klaster -> Grafik -> Tabel)."""
    depok_kecs = _depok_kecamatan_list()
    kategoris = list(
        KategoriUmkm.objects.annotate(total=Count('umkm')).order_by('-total', 'nama').values('id', 'nama', 'total')
    )
    context = {
        'active_menu': 'overview',
        'page_title': 'Analisis UMKM Coffee Shop Depok',
        'page_subtitle': 'Filter interaktif, CRUD langsung ke PostGIS, klaster K-Means, dan peta 11 kecamatan Kota Depok',
        'stats': _base_stats(),
        'depok_kecs': depok_kecs,
        'kategoris': kategoris,
        'harga_choices': HARGA_LABELS.items(),
        'jalan_choices': JALAN_LABELS.items(),
        'cluster_choices': CLUSTER_META.items(),
    }
    return render(request, 'dashboard/overview.html', context)


def faskes(request):
    """Halaman Topik Mandiri Kelompok: Analisis Pemerataan & Aksesibilitas Faskes Kota Depok + CRUD PostGIS."""
    depok_kecs = _depok_kecamatan_list()
    jenis_list = list(
        JenisFaskes.objects.annotate(total=Count('faskes')).order_by('id').values('id', 'nama', 'total')
    )
    context = {
        'active_menu': 'faskes',
        'page_title': 'Analisis Faskes Kota Depok',
        'page_subtitle': 'Pemerataan 28 Rumah Sakit dan 38 Puskesmas resmi Dinkes Depok, uji jangkauan radius, dan CRUD PostGIS',
        'stats': _base_stats(),
        'depok_kecs': depok_kecs,
        'depok_kecs_json': json.dumps(depok_kecs),
        'jenis_list': jenis_list,
        'kelas_choices': KELAS_FASKES_CHOICES,
        'kepemilikan_choices': KEPEMILIKAN_CHOICES,
    }
    return render(request, 'dashboard/faskes.html', context)


def wilayah(request):
    """Dashboard Analisis Wilayah Indonesia sesuai Praktikum 13 (Filter Bertingkat Provinsi -> Kab/Kota -> Kecamatan)."""
    provinces = Provinsi.objects.order_by('name').values('id', 'name')
    context = {
        'active_menu': 'wilayah',
        'page_title': 'Analisis Wilayah Indonesia',
        'page_subtitle': 'Praktikum 13: filter bertingkat Provinsi dan Kabupaten/Kota dengan KPI, grafik Top 10, peta marker, dan ibu kota provinsi',
        'stats': _base_stats(),
        'provinces': provinces,
    }
    return render(request, 'dashboard/wilayah.html', context)


# Redirect mulus dari rute lama ke dashboard terpadu
def legacy_jangkauan_redirect(request):
    return redirect('dashboard:faskes')


def legacy_klaster_redirect(request):
    return redirect('dashboard:overview')


def legacy_umkm_redirect(request):
    return redirect('dashboard:overview')


# ==============================================================================
# JSON APIs (Cross-Filtering Real-Time Tanpa Reload Halaman)
# ==============================================================================

def api_umkm_analisis(request):
    """Endpoint analisis UMKM Depok: menyuplai KPI, choropleth, grafik, pin klaster, dan tabel secara sinkron."""
    kecamatan_id = request.GET.get('kecamatan_id', '').strip()
    klaster = request.GET.get('klaster', '').strip()
    kategori_id = request.GET.get('kategori_id', '').strip()
    harga = request.GET.get('harga', '').strip()

    qs = Umkm.objects.select_related('kecamatan', 'kategori_umkm').all()

    selected_kec = None
    if kecamatan_id.isdigit():
        selected_kec = Kecamatan.objects.filter(pk=int(kecamatan_id), regency_id=DEPOK_REGENCY_ID).first()
        if selected_kec:
            qs = qs.filter(kecamatan=selected_kec)

    if klaster in ('0', '1', '2'):
        qs = qs.filter(klaster=int(klaster))

    if kategori_id.isdigit():
        qs = qs.filter(kategori_umkm_id=int(kategori_id))

    if harga in ('1', '2', '3', '4'):
        qs = qs.filter(kategori_harga=int(harga))

    items = list(qs.order_by('-rating', '-jml_review', 'nama'))
    total = len(items)

    if total > 0:
        avg_rating = round(sum(u.rating or 0 for u in items) / total, 2)
        total_reviews = sum(u.jml_review or 0 for u in items)
        median_reviews = int(statistics.median(u.jml_review or 0 for u in items))
    else:
        avg_rating = 0.0
        total_reviews = 0
        median_reviews = 0

    # Hitungan per kecamatan untuk pewarnaan Choropleth & grafik
    district_counts_qs = (
        qs.values('kecamatan_id', 'kecamatan__name')
        .annotate(total=Count('id'))
        .order_by('-total', 'kecamatan__name')
    )
    district_counts_map = {str(r['kecamatan_id']): r['total'] for r in district_counts_qs}

    if district_counts_qs:
        top_dist_name = district_counts_qs[0]['kecamatan__name']
        top_dist_count = district_counts_qs[0]['total']
    else:
        top_dist_name = '-'
        top_dist_count = 0

    # Grafik 1 (Dinamis ala Praktikum 13):
    # - Jika semua kecamatan: Distribusi UMKM per Kecamatan
    # - Jika 1 kecamatan dipilih: Top Kategori Franchise di kecamatan tersebut
    if selected_kec:
        cat_qs = (
            qs.values('kategori_umkm__nama')
            .annotate(total=Count('id'))
            .order_by('-total', 'kategori_umkm__nama')[:8]
        )
        bar_chart = {
            'title': f'Kategori Franchise di Kec. {selected_kec.name}',
            'subtitle': 'Jumlah kedai berdasarkan afiliasi franchise pada kecamatan terpilih',
            'labels': [r['kategori_umkm__nama'] for r in cat_qs],
            'values': [r['total'] for r in cat_qs],
        }
    else:
        bar_chart = {
            'title': 'Sebaran Coffee Shop per Kecamatan',
            'subtitle': 'Urutan kecamatan Kota Depok berdasarkan jumlah kedai tersaring',
            'labels': [r['kecamatan__name'] for r in district_counts_qs],
            'values': [r['total'] for r in district_counts_qs],
        }

    # Grafik 2 & Ringkasan Klaster K-Means
    cluster_rows = (
        qs.values('klaster')
        .annotate(
            total=Count('id'),
            avg_rating=Avg('rating'),
            avg_review=Avg('jml_review'),
            sum_review=Sum('jml_review'),
        )
        .order_by('klaster')
    )
    cluster_map = {r['klaster']: r for r in cluster_rows}
    cluster_summary = []
    for c_idx in (0, 1, 2):
        row = cluster_map.get(c_idx)
        cluster_summary.append(
            {
                'klaster': c_idx,
                'label': CLUSTER_META[c_idx],
                'total': row['total'] if row else 0,
                'avg_rating': round(row['avg_rating'], 2) if (row and row['avg_rating']) else 0.0,
                'avg_review': round(row['avg_review'], 0) if (row and row['avg_review']) else 0,
            }
        )

    points = [
        {
            'id': u.id,
            'nama': u.nama,
            'latitude': u.latitude,
            'longitude': u.longitude,
            'rating': u.rating,
            'jml_review': u.jml_review or 0,
            'kecamatan_id': u.kecamatan_id,
            'kecamatan': u.kecamatan.name,
            'kategori_id': u.kategori_umkm_id,
            'kategori': u.kategori_umkm.nama,
            'kategori_harga': u.kategori_harga,
            'harga_label': HARGA_LABELS.get(u.kategori_harga, '-'),
            'lokasi_jalan': u.lokasi_jalan,
            'jalan_label': JALAN_LABELS.get(u.lokasi_jalan, '-'),
            'klaster': u.klaster if u.klaster is not None else 1,
            'label_klaster': u.label_klaster or CLUSTER_META.get(u.klaster, '-'),
        }
        for u in items
    ]

    all_kategoris = list(
        KategoriUmkm.objects.annotate(total=Count('umkm'))
        .order_by('-total', 'nama')
        .values('id', 'nama', 'total')
    )
    all_kec_counts = {
        str(k['id']): k['umkm_count']
        for k in _depok_kecamatan_list()
    }

    # Bangun 3 Intisari Temuan Dinamis agar mudah dijelaskan saat presentasi
    k0_c = cluster_summary[0]['total']
    k1_c = cluster_summary[1]['total']
    k2_c = cluster_summary[2]['total']
    k1_rating = cluster_summary[1]['avg_rating']
    k2_rating = cluster_summary[2]['avg_rating']
    indep_cnt = sum(1 for u in items if 'independen' in u.kategori_umkm.nama.lower())
    indep_pct = round(indep_cnt / total * 100, 1) if total else 0.0
    mid_price_cnt = sum(1 for u in items if u.kategori_harga == 3)
    mid_price_pct = round(mid_price_cnt / total * 100, 1) if total else 0.0

    if total == 0:
        umkm_insights = [
            {
                'tag': 'Filter Kosong',
                'headline': 'Tidak ada kedai yang cocok dengan kombinasi filter ini',
                'detail': 'Klik Reset Filter untuk kembali melihat seluruh 190 coffee shop Kota Depok.',
            }
        ]
    elif selected_kec:
        top_cat_name = bar_chart['labels'][0] if bar_chart['labels'] else '-'
        top_cat_val = bar_chart['values'][0] if bar_chart['values'] else 0
        umkm_insights = [
            {
                'tag': f'Profil Kec. {selected_kec.name}',
                'headline': f'{total} kedai dengan rata-rata rating {avg_rating:.2f} / 5.0',
                'detail': f'Terdiri dari {k0_c} K0 Unggulan, {k1_c} K1 Kafe Rumahan, dan {k2_c} K2 Prioritas Kualitas.',
            },
            {
                'tag': 'Komposisi Usaha',
                'headline': f'Didominasi {top_cat_name} ({top_cat_val} kedai)',
                'detail': f'{indep_pct:.0f}% usaha independen dan {mid_price_pct:.0f}% berada di segmen harga Rp25-50rb.',
            },
            {
                'tag': 'Catatan Evaluasi',
                'headline': (
                    'Belum ada kafe unggulan jalan utama (K0 = 0)'
                    if k0_c == 0
                    else (
                        f'{k2_c} kedai perlu peningkatan mutu (K2)'
                        if k2_c > 0
                        else 'Kualitas merata tanpa kedai K2 Prioritas'
                    )
                ),
                'detail': (
                    f'Kec. {selected_kec.name} potensial untuk konsep kafe unggulan baru dengan standar layanan tinggi.'
                    if k0_c == 0
                    else f'Total {total_reviews:,} ulasan pelanggan (median {median_reviews:,} ulasan per kedai).'
                ),
            },
        ]
    else:
        # Cari kecamatan paling jarang dari seluruh Depok saat filter default
        low_dist_name = district_counts_qs[len(district_counts_qs) - 1]['kecamatan__name'] if district_counts_qs else '-'
        low_dist_count = district_counts_qs[len(district_counts_qs) - 1]['total'] if district_counts_qs else 0
        umkm_insights = [
            {
                'tag': 'Kepadatan & Peluang',
                'headline': f'{top_dist_name} terpadat ({top_dist_count} kedai) vs {low_dist_name} terendah ({low_dist_count})',
                'detail': f'Konsentrasi pasar menumpuk di pusat kampus dan kota; {low_dist_name} menunjukkan ruang ekspansi paling terbuka.',
            },
            {
                'tag': 'Karakter Pasar Depok',
                'headline': f'{indep_pct:.1f}% kedai independen, {mid_price_pct:.1f}% harga Rp25-50rb',
                'detail': f'Pasar dikuasai UMKM lokal non-franchise dengan standar kepuasan tinggi (rata-rata rating {avg_rating:.2f}).',
            },
            {
                'tag': 'Temuan K-Means (k=3)',
                'headline': f'{k1_c} kafe rumahan (K1, {k1_rating:.2f}) ungguli {k2_c} kedai jalan ramai (K2, {k2_rating:.2f})',
                'detail': 'Lokasi jalan besar tidak otomatis menjamin rating bagus; klaster K2 menjadi prioritas peningkatan kualitas.',
            },
        ]

    return JsonResponse(
        {
            'summary': {
                'total': total,
                'total_all': Umkm.objects.count(),
                'avg_rating': avg_rating,
                'total_reviews': total_reviews,
                'median_reviews': median_reviews,
                'top_district': top_dist_name,
                'top_district_count': top_dist_count,
                'selected_kecamatan': selected_kec.name if selected_kec else None,
            },
            'insights': umkm_insights,
            'meta': {
                'kategoris': all_kategoris,
                'kecamatan_totals': all_kec_counts,
            },
            'district_counts': district_counts_map,
            'bar_chart': bar_chart,
            'cluster_summary': cluster_summary,
            'points': points,
        }
    )


# ==============================================================================
# CRUD UMKM Langsung di Dashboard (Create, Update, Delete + Auto PostGIS & K-Means)
# ==============================================================================

def _parse_umkm_payload(request):
    """Validasi payload JSON/form untuk tambah & ubah data UMKM Depok."""
    try:
        if request.content_type and 'application/json' in request.content_type:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        else:
            payload = request.POST
    except (ValueError, UnicodeDecodeError):
        return None, 'Format data permintaan tidak valid.'

    nama = str(payload.get('nama', '')).strip()
    if not nama or len(nama) < 2:
        return None, 'Nama coffee shop minimal 2 karakter.'
    nama = nama[:100]

    # Kategori: bisa pilih existing atau buat baru langsung
    kategori_baru = str(payload.get('kategori_baru', '')).strip()
    kategori_id_raw = str(payload.get('kategori_umkm_id', '')).strip()
    kategori_obj = None
    if kategori_baru:
        kategori_obj, _ = KategoriUmkm.objects.get_or_create(nama=kategori_baru[:45])
    elif kategori_id_raw.isdigit():
        kategori_obj = KategoriUmkm.objects.filter(pk=int(kategori_id_raw)).first()
    if kategori_obj is None:
        return None, 'Pilih kategori franchise atau isi nama kategori baru.'

    # Koordinat wajib numerik valid
    try:
        latitude = round(float(str(payload.get('latitude', '')).replace(',', '.').strip()), 6)
        longitude = round(float(str(payload.get('longitude', '')).replace(',', '.').strip()), 6)
    except ValueError:
        return None, 'Latitude dan Longitude harus berupa angka desimal yang valid.'

    if not (-6.60 <= latitude <= -6.20 and 106.65 <= longitude <= 107.05):
        return None, 'Koordinat berada jauh di luar wilayah Kota Depok (Lat -6.60 s.d. -6.20, Lng 106.65 s.d. 107.05).'

    pt = Point(longitude, latitude, srid=4326)

    # Deteksi otomatis kecamatan via PostGIS Point-in-Polygon (prioritas), fallback ke dropdown
    detected_kec = Kecamatan.objects.filter(
        regency_id=DEPOK_REGENCY_ID,
        batas_wilayah__contains=pt,
    ).first()
    kec_id_raw = str(payload.get('kecamatan_id', '')).strip()
    if detected_kec is not None:
        kecamatan_obj = detected_kec
    elif kec_id_raw.isdigit():
        kecamatan_obj = Kecamatan.objects.filter(pk=int(kec_id_raw), regency_id=DEPOK_REGENCY_ID).first()
    else:
        kecamatan_obj = None

    if kecamatan_obj is None:
        return None, 'Koordinat berada di luar 11 poligon kecamatan Depok dan kecamatan belum dipilih.'

    # Rating & Jumlah Review
    try:
        rating = round(float(str(payload.get('rating', '')).replace(',', '.').strip()), 2)
    except ValueError:
        return None, 'Rating harus berupa angka antara 1.0 sampai 5.0.'
    if not (1.0 <= rating <= 5.0):
        return None, 'Rating harus berada di antara 1.0 sampai 5.0.'

    try:
        jml_review = int(str(payload.get('jml_review', '0')).strip())
    except ValueError:
        return None, 'Jumlah review harus berupa bilangan bulat.'
    if jml_review < 0:
        return None, 'Jumlah review tidak boleh negatif.'

    # Kisaran Harga (1-4) & Akses Jalan (1-6)
    try:
        kategori_harga = int(str(payload.get('kategori_harga', '3')).strip())
        lokasi_jalan = int(str(payload.get('lokasi_jalan', '3')).strip())
    except ValueError:
        return None, 'Kisaran harga dan akses jalan tidak valid.'

    if kategori_harga not in HARGA_LABELS:
        return None, 'Pilihan kisaran harga harus antara 1 sampai 4.'
    if lokasi_jalan not in JALAN_LABELS:
        return None, 'Pilihan akses jalan harus antara 1 sampai 6.'

    return {
        'nama': nama,
        'kategori_umkm': kategori_obj,
        'kecamatan': kecamatan_obj,
        'detected_by_postgis': detected_kec is not None,
        'latitude': latitude,
        'longitude': longitude,
        'lokasi_geometry': pt,
        'rating': rating,
        'jml_review': jml_review,
        'kategori_harga': kategori_harga,
        'lokasi_jalan': lokasi_jalan,
    }, None


@require_GET
def api_detect_kecamatan(request):
    """Deteksi kecamatan Kota Depok secara real-time memakai PostGIS Point-in-Polygon."""
    try:
        lat = float(request.GET.get('lat', ''))
        lng = float(request.GET.get('lng', ''))
    except ValueError:
        return JsonResponse({'found': False, 'error': 'Koordinat tidak valid.'}, status=400)

    pt = Point(lng, lat, srid=4326)
    kec = Kecamatan.objects.filter(
        regency_id=DEPOK_REGENCY_ID,
        batas_wilayah__contains=pt,
    ).first()
    if not kec:
        return JsonResponse({'found': False})
    return JsonResponse({'found': True, 'id': kec.id, 'name': kec.name})


@require_POST
def api_umkm_create(request):
    """Tambah coffee shop baru langsung dari dashboard lalu hitung ulang klaster K-Means."""
    data, error = _parse_umkm_payload(request)
    if error:
        return JsonResponse({'ok': False, 'error': error}, status=400)

    detected = data.pop('detected_by_postgis')
    with transaction.atomic():
        obj = Umkm.objects.create(**data)
        recompute_all_umkm_clusters()
        obj.refresh_from_db()

    return JsonResponse(
        {
            'ok': True,
            'message': (
                f'Berhasil menambahkan "{obj.nama}" di Kec. {obj.kecamatan.name} '
                f'(masuk Klaster {obj.klaster}: {obj.label_klaster}).'
            ),
            'detected_by_postgis': detected,
            'item': {
                'id': obj.id,
                'nama': obj.nama,
                'kecamatan_id': obj.kecamatan_id,
                'kecamatan': obj.kecamatan.name,
                'klaster': obj.klaster,
                'label_klaster': obj.label_klaster,
            },
        },
        status=201,
    )


@require_POST
def api_umkm_update(request, umkm_id):
    """Perbarui data coffee shop langsung dari dashboard lalu hitung ulang klaster K-Means."""
    obj = get_object_or_404(Umkm, pk=umkm_id)
    data, error = _parse_umkm_payload(request)
    if error:
        return JsonResponse({'ok': False, 'error': error}, status=400)

    data.pop('detected_by_postgis')
    with transaction.atomic():
        for field, val in data.items():
            setattr(obj, field, val)
        obj.save()
        recompute_all_umkm_clusters()
        obj.refresh_from_db()

    return JsonResponse(
        {
            'ok': True,
            'message': (
                f'Berhasil memperbarui "{obj.nama}" di Kec. {obj.kecamatan.name} '
                f'(Klaster {obj.klaster}: {obj.label_klaster}).'
            ),
            'item': {
                'id': obj.id,
                'nama': obj.nama,
                'kecamatan_id': obj.kecamatan_id,
                'kecamatan': obj.kecamatan.name,
                'klaster': obj.klaster,
                'label_klaster': obj.label_klaster,
            },
        }
    )


@require_POST
def api_umkm_delete(request, umkm_id):
    """Hapus coffee shop langsung dari dashboard lalu hitung ulang klaster K-Means."""
    obj = get_object_or_404(Umkm, pk=umkm_id)
    nama = obj.nama
    kec_name = obj.kecamatan.name
    with transaction.atomic():
        obj.delete()
        recompute_all_umkm_clusters()

    return JsonResponse(
        {
            'ok': True,
            'message': f'"{nama}" (Kec. {kec_name}) berhasil dihapus dari basis data.',
        }
    )


# ==============================================================================
# Faskes Kota Depok: API Analisis Pemerataan + CRUD Langsung di Dashboard
# ==============================================================================

def api_faskes_analisis(request):
    """Endpoint analisis Faskes Depok: KPI, 3 intisari dinamis, kesiapan 11 kecamatan, grafik, pin, dan tabel."""
    kecamatan_id = request.GET.get('kecamatan_id', '').strip()
    jenis_id = request.GET.get('jenis_id', '').strip()
    kelas = request.GET.get('kelas', '').strip()
    bpjs = request.GET.get('bpjs', '').strip()
    igd = request.GET.get('igd', '').strip()
    kepemilikan = request.GET.get('kepemilikan', '').strip()

    qs = Faskes.objects.select_related('kecamatan', 'jenis_faskes').all()

    selected_kec = None
    if kecamatan_id.isdigit():
        selected_kec = Kecamatan.objects.filter(pk=int(kecamatan_id), regency_id=DEPOK_REGENCY_ID).first()
        if selected_kec:
            qs = qs.filter(kecamatan=selected_kec)

    if jenis_id.isdigit():
        qs = qs.filter(jenis_faskes_id=int(jenis_id))

    if kelas:
        qs = qs.filter(kelas_faskes=kelas)

    if bpjs == '1':
        qs = qs.filter(status_bpjs=True)
    elif bpjs == '0':
        qs = qs.filter(status_bpjs=False)

    if igd == '1':
        qs = qs.filter(igd_24_jam=True)
    elif igd == '0':
        qs = qs.filter(igd_24_jam=False)

    if kepemilikan:
        qs = qs.filter(status_kepemilikan=kepemilikan)

    items = list(qs.order_by('jenis_faskes_id', 'kecamatan__name', 'nama'))
    total = len(items)

    rsu_count = sum(1 for f in items if f.jenis_faskes.nama == 'RS Umum')
    rsk_count = sum(1 for f in items if f.jenis_faskes.nama == 'RS Khusus')
    rs_total = rsu_count + rsk_count
    puskesmas_count = sum(1 for f in items if f.jenis_faskes.nama == 'Puskesmas')
    bpjs_count = sum(1 for f in items if f.status_bpjs)
    igd_count = sum(1 for f in items if f.igd_24_jam)
    pemerintah_count = sum(1 for f in items if f.status_kepemilikan == 'Pemerintah')
    swasta_count = total - pemerintah_count

    # Hitungan choropleth per kecamatan berdasarkan filter aktif
    district_counts_qs = (
        qs.values('kecamatan_id', 'kecamatan__name')
        .annotate(total=Count('id'))
        .order_by('-total', 'kecamatan__name')
    )
    district_counts_map = {str(r['kecamatan_id']): r['total'] for r in district_counts_qs}

    # Matriks kesiapan layanan pada seluruh 11 kecamatan (dari dataset penuh untuk deteksi blank-spot RS)
    depok_kecs = list(Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID).order_by('name'))
    all_faskes = list(Faskes.objects.select_related('jenis_faskes', 'kecamatan').all())
    by_kec_all = {k.id: [] for k in depok_kecs}
    for f in all_faskes:
        if f.kecamatan_id in by_kec_all:
            by_kec_all[f.kecamatan_id].append(f)

    district_readiness = []
    kecamatan_tanpa_rs = []
    for k in depok_kecs:
        flist = by_kec_all[k.id]
        k_rs = sum(1 for x in flist if 'rs ' in x.jenis_faskes.nama.lower())
        k_pkm = sum(1 for x in flist if x.jenis_faskes.nama == 'Puskesmas')
        k_igd = sum(1 for x in flist if x.igd_24_jam)
        k_bpjs = sum(1 for x in flist if x.status_bpjs)
        if k_rs == 0:
            status = 'Prioritas (Tanpa RS)'
            kecamatan_tanpa_rs.append(k.name)
        elif k_rs >= 2 and k_pkm >= 2:
            status = 'Lengkap'
        else:
            status = 'Cukup'
        district_readiness.append(
            {
                'id': k.id,
                'name': k.name,
                'total': len(flist),
                'rs_count': k_rs,
                'pkm_count': k_pkm,
                'igd_count': k_igd,
                'bpjs_count': k_bpjs,
                'status': status,
            }
        )
    district_readiness.sort(key=lambda r: (-r['total'], r['name']))

    # Grafik 1: Sebaran per Kecamatan (default) atau Komposisi Kelas Faskes (saat 1 kecamatan dipilih)
    if selected_kec:
        kelas_counts = {}
        for f in items:
            kelas_counts[f.kelas_faskes] = kelas_counts.get(f.kelas_faskes, 0) + 1
        ordered_kelas = [k for k in KELAS_FASKES_CHOICES if k in kelas_counts]
        bar_chart = {
            'title': f'Komposisi Kelas Faskes di Kec. {selected_kec.name}',
            'subtitle': 'Distribusi tingkatan rujukan (RS Kelas A/B/C dan FKTP Puskesmas)',
            'labels': ordered_kelas,
            'values': [kelas_counts[k] for k in ordered_kelas],
        }
    else:
        # Tampilkan seluruh 11 kecamatan agar kecamatan minim seperti Limo & Cipayung tetap terlihat kontrasnya
        counts_by_name = {r['kecamatan__name']: r['total'] for r in district_counts_qs}
        sorted_kecs = sorted(depok_kecs, key=lambda k: (-counts_by_name.get(k.name, 0), k.name))
        bar_chart = {
            'title': 'Sebaran Faskes di 11 Kecamatan Depok',
            'subtitle': 'Membandingkan kelengkapan fasilitas dari kecamatan terpadat hingga terendah',
            'labels': [k.name for k in sorted_kecs],
            'values': [counts_by_name.get(k.name, 0) for k in sorted_kecs],
        }

    # Grafik 2: Proporsi Jenis Faskes
    all_jenis = list(JenisFaskes.objects.annotate(total=Count('faskes')).order_by('id').values('id', 'nama', 'total'))
    jenis_counts_filtered = {}
    for f in items:
        jenis_counts_filtered[f.jenis_faskes.nama] = jenis_counts_filtered.get(f.jenis_faskes.nama, 0) + 1
    jenis_summary = [
        {
            'id': j['id'],
            'nama': j['nama'],
            'total': jenis_counts_filtered.get(j['nama'], 0),
        }
        for j in all_jenis
    ]

    # 3 Intisari Temuan Dinamis untuk Presentasi
    top_dist_name = district_counts_qs[0]['kecamatan__name'] if district_counts_qs else '-'
    top_dist_count = district_counts_qs[0]['total'] if district_counts_qs else 0
    bpjs_pct = round(bpjs_count / total * 100, 1) if total else 0.0
    igd_pct = round(igd_count / total * 100, 1) if total else 0.0

    if total == 0:
        insights = [
            {
                'tag': 'Filter Kosong',
                'headline': 'Tidak ada faskes yang cocok dengan kombinasi filter ini',
                'detail': 'Klik Reset Filter untuk kembali melihat seluruh fasilitas kesehatan Kota Depok.',
            }
        ]
    elif selected_kec:
        sel_ready = next((r for r in district_readiness if r['id'] == selected_kec.id), None)
        status_txt = sel_ready['status'] if sel_ready else '-'
        insights = [
            {
                'tag': f'Status Kec. {selected_kec.name}',
                'headline': f'{total} faskes tersaring (Status Wilayah: {status_txt})',
                'detail': f'Terdiri dari {rsu_count} RS Umum, {rsk_count} RS Khusus, dan {puskesmas_count} Puskesmas.',
            },
            {
                'tag': 'Cakupan BPJS & Darurat',
                'headline': f'{bpjs_count} menerima BPJS ({bpjs_pct:.0f}%) · {igd_count} layanan 24 Jam',
                'detail': f'Kepemilikan: {pemerintah_count} fasilitas Pemerintah dan {swasta_count} Swasta.',
            },
            {
                'tag': 'Rekomendasi Spasial',
                'headline': (
                    'Wilayah tanpa RS: warga bergantung pada rujukan kecamatan tetangga'
                    if rs_total == 0
                    else 'Gunakan mode Uji Radius di peta untuk cek jarak ke RS terdekat'
                ),
                'detail': (
                    f'Klik sembarang titik di Kec. {selected_kec.name} pada peta untuk mengukur jarak riil ke RS/IGD terdekat.'
                ),
            },
        ]
    else:
        tanpa_rs_label = ', '.join(kecamatan_tanpa_rs) if kecamatan_tanpa_rs else 'Tidak ada'
        non_bpjs_names = [f.nama for f in items if not f.status_bpjs][:3]
        non_bpjs_note = (
            f'Non-BPJS: {", ".join(non_bpjs_names)}.'
            if non_bpjs_names
            else 'Seluruh faskes tersaring menerima BPJS Kesehatan.'
        )
        insights = [
            {
                'tag': 'Kesenjangan Wilayah',
                'headline': f'{len(kecamatan_tanpa_rs)} kecamatan tanpa RS ({tanpa_rs_label})',
                'detail': f'Bandingkan dengan {top_dist_name} ({top_dist_count} faskes); warga di wilayah tanpa RS perlu merujuk ke kecamatan sebelah.',
            },
            {
                'tag': 'Struktur Rujukan Depok',
                'headline': f'{rs_total} Rumah Sakit ({rsu_count} RSU, {rsk_count} RSK) & {puskesmas_count} Puskesmas',
                'detail': 'RSUI (Beji) menjadi satu-satunya RS rujukan tertinggi Kelas A di Kota Depok.',
            },
            {
                'tag': 'Akses BPJS & 24 Jam',
                'headline': f'{bpjs_pct:.1f}% menerima BPJS ({bpjs_count}/{total}) · {igd_count} siap 24 Jam',
                'detail': f'{non_bpjs_note} Termasuk 12 Puskesmas PONED 24 Jam resmi Dinkes Depok.',
            },
        ]

    points = [
        {
            'id': f.id,
            'nama': f.nama,
            'jenis_id': f.jenis_faskes_id,
            'jenis': f.jenis_faskes.nama,
            'kelas_faskes': f.kelas_faskes,
            'status_kepemilikan': f.status_kepemilikan,
            'kecamatan_id': f.kecamatan_id,
            'kecamatan': f.kecamatan.name,
            'alamat': f.alamat,
            'latitude': f.latitude,
            'longitude': f.longitude,
            'status_bpjs': f.status_bpjs,
            'igd_24_jam': f.igd_24_jam,
            'sumber_referensi': f.sumber_referensi,
        }
        for f in items
    ]

    all_kec_counts = {str(k['id']): k['faskes_count'] for k in _depok_kecamatan_list()}

    return JsonResponse(
        {
            'summary': {
                'total': total,
                'total_all': len(all_faskes),
                'rs_total': rs_total,
                'rsu_count': rsu_count,
                'rsk_count': rsk_count,
                'puskesmas_count': puskesmas_count,
                'bpjs_count': bpjs_count,
                'bpjs_pct': bpjs_pct,
                'igd_count': igd_count,
                'igd_pct': igd_pct,
                'pemerintah_count': pemerintah_count,
                'swasta_count': swasta_count,
                'top_district': top_dist_name,
                'top_district_count': top_dist_count,
                'kecamatan_tanpa_rs': kecamatan_tanpa_rs,
                'selected_kecamatan': selected_kec.name if selected_kec else None,
            },
            'insights': insights,
            'meta': {
                'jenis_list': all_jenis,
                'kecamatan_totals': all_kec_counts,
            },
            'district_counts': district_counts_map,
            'district_readiness': district_readiness,
            'bar_chart': bar_chart,
            'jenis_summary': jenis_summary,
            'points': points,
        }
    )


def _parse_faskes_payload(request):
    """Validasi payload JSON/form untuk tambah & ubah data Faskes Kota Depok."""
    try:
        if request.content_type and 'application/json' in request.content_type:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        else:
            payload = request.POST
    except (ValueError, UnicodeDecodeError):
        return None, 'Format data permintaan tidak valid.'

    nama = str(payload.get('nama', '')).strip()
    if not nama or len(nama) < 3:
        return None, 'Nama fasilitas kesehatan minimal 3 karakter.'
    nama = nama[:120]

    jenis_baru = str(payload.get('jenis_baru', '')).strip()
    jenis_id_raw = str(payload.get('jenis_faskes_id', '')).strip()
    jenis_obj = None
    if jenis_baru:
        jenis_obj, _ = JenisFaskes.objects.get_or_create(nama=jenis_baru[:50])
    elif jenis_id_raw.isdigit():
        jenis_obj = JenisFaskes.objects.filter(pk=int(jenis_id_raw)).first()
    if jenis_obj is None:
        return None, 'Pilih jenis faskes atau masukkan nama jenis baru.'

    try:
        latitude = round(float(str(payload.get('latitude', '')).replace(',', '.').strip()), 6)
        longitude = round(float(str(payload.get('longitude', '')).replace(',', '.').strip()), 6)
    except ValueError:
        return None, 'Latitude dan Longitude harus berupa angka desimal yang valid.'

    if not (-6.60 <= latitude <= -6.20 and 106.65 <= longitude <= 107.05):
        return None, 'Koordinat berada di luar rentang wilayah Kota Depok.'

    pt = Point(longitude, latitude, srid=4326)
    detected_kec = Kecamatan.objects.filter(
        regency_id=DEPOK_REGENCY_ID,
        batas_wilayah__contains=pt,
    ).first()
    kec_id_raw = str(payload.get('kecamatan_id', '')).strip()
    if detected_kec is not None:
        kecamatan_obj = detected_kec
    elif kec_id_raw.isdigit():
        kecamatan_obj = Kecamatan.objects.filter(pk=int(kec_id_raw), regency_id=DEPOK_REGENCY_ID).first()
    else:
        kecamatan_obj = None

    if kecamatan_obj is None:
        return None, 'Koordinat berada di luar 11 poligon kecamatan Depok dan kecamatan belum dipilih.'

    kelas_faskes = str(payload.get('kelas_faskes', 'FKTP')).strip()[:20] or 'FKTP'
    status_kepemilikan = str(payload.get('status_kepemilikan', 'Pemerintah')).strip()[:30] or 'Pemerintah'
    alamat = str(payload.get('alamat', '')).strip()
    sumber_referensi = str(payload.get('sumber_referensi', 'Input Dashboard WebGIS')).strip()[:200] or 'Input Dashboard WebGIS'

    def _as_bool(v):
        if isinstance(v, bool):
            return v
        return str(v).strip().lower() in ('1', 'true', 'ya', 'yes', 'on')

    return {
        'nama': nama,
        'jenis_faskes': jenis_obj,
        'kecamatan': kecamatan_obj,
        'kelas_faskes': kelas_faskes,
        'status_kepemilikan': status_kepemilikan,
        'alamat': alamat,
        'latitude': latitude,
        'longitude': longitude,
        'status_bpjs': _as_bool(payload.get('status_bpjs', True)),
        'igd_24_jam': _as_bool(payload.get('igd_24_jam', False)),
        'sumber_referensi': sumber_referensi,
        'lokasi_geometry': pt,
    }, None


@require_POST
def api_faskes_create(request):
    """Tambah fasilitas kesehatan baru langsung dari dashboard."""
    data, error = _parse_faskes_payload(request)
    if error:
        return JsonResponse({'ok': False, 'error': error}, status=400)

    obj = Faskes.objects.create(**data)
    return JsonResponse(
        {
            'ok': True,
            'message': f'Berhasil menambahkan "{obj.nama}" ({obj.jenis_faskes.nama}) di Kec. {obj.kecamatan.name}.',
            'item': {
                'id': obj.id,
                'nama': obj.nama,
                'kecamatan': obj.kecamatan.name,
                'jenis': obj.jenis_faskes.nama,
            },
        },
        status=201,
    )


@require_POST
def api_faskes_update(request, faskes_id):
    """Perbarui data fasilitas kesehatan langsung dari dashboard."""
    obj = get_object_or_404(Faskes, pk=faskes_id)
    data, error = _parse_faskes_payload(request)
    if error:
        return JsonResponse({'ok': False, 'error': error}, status=400)

    for field, val in data.items():
        setattr(obj, field, val)
    obj.save()

    return JsonResponse(
        {
            'ok': True,
            'message': f'Berhasil memperbarui "{obj.nama}" di Kec. {obj.kecamatan.name}.',
            'item': {
                'id': obj.id,
                'nama': obj.nama,
                'kecamatan': obj.kecamatan.name,
                'jenis': obj.jenis_faskes.nama,
            },
        }
    )


@require_POST
def api_faskes_delete(request, faskes_id):
    """Hapus fasilitas kesehatan langsung dari dashboard."""
    obj = get_object_or_404(Faskes, pk=faskes_id)
    nama = obj.nama
    kec_name = obj.kecamatan.name
    obj.delete()
    return JsonResponse(
        {
            'ok': True,
            'message': f'"{nama}" (Kec. {kec_name}) berhasil dihapus dari basis data.',
        }
    )


def depok_kecamatan_geojson(request):
    """Mengembalikan GeoJSON FeatureCollection batas poligon 11 kecamatan Kota Depok dari PostGIS."""
    qs = (
        Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID, batas_wilayah__isnull=False)
        .annotate(umkm_count=Count('umkm'))
        .order_by('id')
    )
    features = []
    for kec in qs:
        geom = kec.batas_wilayah.simplify(0.00025, preserve_topology=True)
        if geom.empty:
            geom = kec.batas_wilayah
        features.append(
            {
                'type': 'Feature',
                'id': kec.id,
                'properties': {
                    'id': kec.id,
                    'name': kec.name,
                    'alt_name': kec.alt_name,
                    'latitude': kec.latitude,
                    'longitude': kec.longitude,
                    'umkm_count': kec.umkm_count,
                },
                'geometry': json.loads(geom.geojson),
            }
        )
    return JsonResponse({'type': 'FeatureCollection', 'features': features})


def api_kabkota(request):
    """API Praktikum 13: daftar Kabupaten/Kota sesuai Provinsi terpilih."""
    province_id = request.GET.get('province_id', '').strip()
    if not province_id.isdigit():
        return JsonResponse({'results': []})
    data = (
        Kabkota.objects.filter(province_id=int(province_id))
        .order_by('name')
        .values('id', 'name')
    )
    return JsonResponse({'results': list(data)})


def api_analisis(request):
    """API Praktikum 13: KPI, grafik batang horizontal Top 10, marker peta, dan tabel wilayah Indonesia."""
    province_id = request.GET.get('province_id', '').strip()
    regency_id = request.GET.get('regency_id', '').strip()

    selected_province = Provinsi.objects.filter(pk=int(province_id)).first() if province_id.isdigit() else None
    selected_regency = None
    if regency_id.isdigit():
        reg_qs = Kabkota.objects.all()
        if selected_province:
            reg_qs = reg_qs.filter(province=selected_province)
        selected_regency = reg_qs.filter(pk=int(regency_id)).first()

    # 1. KPI mengikuti wilayah aktif
    if selected_regency:
        province_count = 1
        regency_count = 1
        district_count = Kecamatan.objects.filter(regency=selected_regency).count()
    elif selected_province:
        province_count = 1
        regency_count = Kabkota.objects.filter(province=selected_province).count()
        district_count = Kecamatan.objects.filter(regency__province=selected_province).count()
    else:
        province_count = Provinsi.objects.count()
        regency_count = Kabkota.objects.count()
        district_count = Kecamatan.objects.count()

    # 2. Grafik Top 10 mengikuti filter aktif
    if selected_regency:
        chart_qs = Kecamatan.objects.filter(regency=selected_regency).order_by('name')[:10]
        chart = {
            'title': f'10 Kecamatan di {selected_regency.name}',
            'labels': [item.name for item in chart_qs],
            'values': [1 for item in chart_qs],
        }
    elif selected_province:
        chart_qs = (
            Kabkota.objects.filter(province=selected_province)
            .annotate(total_kecamatan=Count('kecamatan'))
            .order_by('-total_kecamatan', 'name')[:10]
        )
        chart = {
            'title': f'10 Kabupaten/Kota dengan Kecamatan Terbanyak di {selected_province.name}',
            'labels': [item.name for item in chart_qs],
            'values': [item.total_kecamatan for item in chart_qs],
        }
    else:
        chart_qs = (
            Provinsi.objects.annotate(total_kabkota=Count('kabkota'))
            .order_by('-total_kabkota', 'name')[:10]
        )
        chart = {
            'title': '10 Provinsi dengan Kabupaten/Kota Terbanyak',
            'labels': [item.name for item in chart_qs],
            'values': [item.total_kabkota for item in chart_qs],
        }

    # 3. Level peta & baris tabel
    if selected_regency:
        level = 'kecamatan'
        map_qs = Kecamatan.objects.filter(regency=selected_regency)
        rows = (
            Kecamatan.objects.filter(regency=selected_regency)
            .select_related('regency', 'regency__province')
            .order_by('name')
        )
        table_rows = [
            {
                'id': item.id,
                'name': item.name,
                'parent': item.regency.name,
                'capital': nama_ibu_kota(item.regency.province.name),
                'province': item.regency.province.name,
            }
            for item in rows
        ]
    elif selected_province:
        level = 'kabupaten_kota'
        map_qs = Kabkota.objects.filter(province=selected_province)
        rows = (
            Kabkota.objects.filter(province=selected_province)
            .select_related('province')
            .order_by('name')
        )
        table_rows = [
            {
                'id': item.id,
                'name': item.name,
                'parent': item.province.name,
                'capital': nama_ibu_kota(item.province.name),
                'province': item.province.name,
            }
            for item in rows
        ]
    else:
        level = 'provinsi'
        map_qs = Provinsi.objects.all()
        rows = Provinsi.objects.all().order_by('name')
        table_rows = [
            {
                'id': item.id,
                'name': item.name,
                'parent': '-',
                'capital': nama_ibu_kota(item.name),
                'province': item.name,
            }
            for item in rows
        ]

    map_points = [
        {
            'id': item.id,
            'name': item.name,
            'latitude': item.latitude,
            'longitude': item.longitude,
        }
        for item in map_qs.exclude(latitude=0).exclude(longitude=0)
    ]

    return JsonResponse(
        {
            'summary': {
                'provinces': province_count,
                'regencies': regency_count,
                'districts': district_count,
            },
            'chart': chart,
            'level': level,
            'map_points': map_points,
            'rows': table_rows,
        }
    )
