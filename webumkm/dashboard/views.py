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
    0: 'Kafe Premium',
    1: 'Kafe Menengah Favorit',
    2: 'Kedai Ekonomis & Rintisan',
}

KELAS_FASKES_CHOICES = ['Kelas A', 'Kelas B', 'Kelas C', 'Kelas D', 'Klinik Utama', 'FKTP']
KEPEMILIKAN_CHOICES = ['Pemerintah', 'Swasta']
AKSES_JALAN_CHOICES = ['Jalan Raya', 'Sedang', 'Gang']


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
        'page_subtitle': 'Pemerataan 27 Rumah Sakit, 38 Puskesmas resmi Dinkes Depok, & 59 Klinik, uji radius 1-8 km, akses jalan OSM, dan CRUD PostGIS',
        'stats': _base_stats(),
        'depok_kecs': depok_kecs,
        'depok_kecs_json': json.dumps(depok_kecs),
        'jenis_list': jenis_list,
        'kelas_choices': KELAS_FASKES_CHOICES,
        'kepemilikan_choices': KEPEMILIKAN_CHOICES,
        'akses_jalan_choices': AKSES_JALAN_CHOICES,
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


def rute(request):
    """Pencari Lokasi, Rute Jalan Riil (OSRM) & Ringkasan Sebaran Wilayah Kota Depok."""
    context = {
        'active_menu': 'rute',
        'page_title': 'Pencari Lokasi & Rute Akses Depok',
        'page_subtitle': 'Pencarian direktori 124 Faskes & 190 UMKM Depok, estimasi rute jalan riil, dan ringkasan sebaran per kecamatan',
        'stats': _base_stats(),
    }
    return render(request, 'dashboard/rute.html', context)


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
    klasters_raw = request.GET.get('klasters', '').strip()
    kategori_id = request.GET.get('kategori_id', '').strip()
    harga = request.GET.get('harga', '').strip()

    qs = Umkm.objects.select_related('kecamatan', 'kategori_umkm').all()

    selected_kec = None
    if kecamatan_id.isdigit():
        selected_kec = Kecamatan.objects.filter(pk=int(kecamatan_id), regency_id=DEPOK_REGENCY_ID).first()
        if selected_kec:
            qs = qs.filter(kecamatan=selected_kec)

    if klasters_raw == 'none':
        qs = qs.none()
    elif klasters_raw:
        parsed_k = [int(x) for x in klasters_raw.split(',') if x.strip() in ('0', '1', '2')]
        if parsed_k:
            qs = qs.filter(klaster__in=parsed_k)
    elif klaster in ('0', '1', '2'):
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
        # Hitung peringkat kecamatan & rata-rata kota Depok dari seluruh UMKM
        all_umkm_qs = Umkm.objects.all()
        city_avg_rating = round(all_umkm_qs.aggregate(avg=Avg('rating'))['avg'] or 0, 2)
        all_kec_rank = list(
            all_umkm_qs.values('kecamatan_id')
            .annotate(total=Count('id'))
            .order_by('-total', 'kecamatan_id')
        )
        rank_pos = next((idx + 1 for idx, r in enumerate(all_kec_rank) if r['kecamatan_id'] == selected_kec.id), '-')
        rating_cmp = 'di atas' if avg_rating > city_avg_rating else ('setara' if avg_rating == city_avg_rating else 'di bawah')

        most_reviewed = max(items, key=lambda u: (u.jml_review or 0, u.rating or 0))
        top_cat_name = bar_chart['labels'][0] if bar_chart['labels'] else '-'
        top_cat_val = bar_chart['values'][0] if bar_chart['values'] else 0
        main_road_cnt = sum(1 for u in items if u.lokasi_jalan in (1, 2, 4, 6))
        main_road_pct = round(main_road_cnt / total * 100) if total else 0

        umkm_insights = [
            {
                'tag': f'Posisi Kec. {selected_kec.name}',
                'headline': f'Peringkat #{rank_pos} dari 11 kecamatan ({total} kedai)',
                'detail': f'Rata-rata rating {avg_rating:.2f} ({rating_cmp} rata-rata Depok {city_avg_rating:.2f}); terdiri dari {k0_c} K0, {k1_c} K1, dan {k2_c} K2.',
            },
            {
                'tag': 'Kedai Paling Diulas',
                'headline': f'{most_reviewed.nama} ({(most_reviewed.jml_review or 0):,} ulasan, ★ {most_reviewed.rating})',
                'detail': f'Kategori terbanyak di kecamatan ini adalah {top_cat_name} ({top_cat_val} kedai), dengan {mid_price_pct:.0f}% di kisaran Rp25-50rb.',
            },
            {
                'tag': 'Lokasi Jalan & Segmen',
                'headline': f'{indep_pct:.0f}% kedai independen · {main_road_pct}% di jalan utama/arteri',
                'detail': f'Segmen bisnis di kecamatan ini: {k0_c} K0 Premium, {k1_c} K1 Menengah Favorit, dan {k2_c} K2 Ekonomis/Rintisan.',
            },
        ]
    else:
        low_dist_name = district_counts_qs[len(district_counts_qs) - 1]['kecamatan__name'] if district_counts_qs else '-'
        low_dist_count = district_counts_qs[len(district_counts_qs) - 1]['total'] if district_counts_qs else 0
        umkm_insights = [
            {
                'tag': 'Sebaran Wilayah',
                'headline': f'Menumpuk di {top_dist_name} ({top_dist_count} kedai), paling sedikit di {low_dist_name} ({low_dist_count})',
                'detail': f'Dari {len(district_counts_qs)} kecamatan tersaring, kedai kopi terkonsentrasi di sekitar kampus dan pusat kota.',
            },
            {
                'tag': 'Karakter Pasar',
                'headline': f'Didominasi kedai lokal independen ({indep_pct:.1f}%)',
                'detail': f'Bukan dikuasai franchise besar, dengan mayoritas harga berada di kelas menengah Rp25-50rb ({mid_price_pct:.1f}%).',
            },
            {
                'tag': 'Segmentasi K-Means (k=3)',
                'headline': f'K1 Menengah Favorit ({k1_c} kedai, ★ {k1_rating:.2f}) jadi tulang punggung pasar',
                'detail': f'K0 Kafe Premium ({k0_c} kedai, >Rp50rb) paling ramai ulasan, sedangkan K2 Ekonomis & Rintisan ({k2_c} kedai, ★ {k2_rating:.2f}) masih perlu eksposur.',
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


@require_GET
def api_geocode(request):
    """Geocoding alamat/lokasi sekitar Depok memakai OpenStreetMap Nominatim."""
    import urllib.parse
    import urllib.request

    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'results': [], 'error': 'Masukkan minimal 2 karakter alamat.'}, status=400)

    search_q = q if ('depok' in q.lower() or 'jakarta' in q.lower() or 'lenteng' in q.lower()) else f'{q}, Depok'
    params = urllib.parse.urlencode(
        {
            'q': search_q,
            'format': 'jsonv2',
            'limit': 5,
            'countrycodes': 'id',
            'viewbox': '106.68,-6.50,106.95,-6.28',
            'bounded': 0,
            'accept-language': 'id',
        }
    )
    url = f'https://nominatim.openstreetmap.org/search?{params}'
    req = urllib.request.Request(
        url,
        headers={'User-Agent': 'WebGIS-Depok-STTNF/1.0 (Praktikum SIG STT Terpadu Nurul Fikri)'},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = json.loads(resp.read().decode('utf-8'))
        results = []
        for item in raw[:5]:
            disp = item.get('display_name', '')
            short = ', '.join([p.strip() for p in disp.split(',')[:3]])
            results.append(
                {
                    'short_name': short or disp,
                    'display_name': disp,
                    'lat': round(float(item['lat']), 6),
                    'lng': round(float(item['lon']), 6),
                }
            )
        return JsonResponse({'results': results})
    except Exception:
        return JsonResponse(
            {'results': [], 'error': 'Layanan pencarian alamat Nominatim sedang sibuk. Coba klik langsung di peta.'},
            status=502,
        )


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
    """Endpoint analisis Faskes Depok (124 faskes): KPI, 3 intisari dinamis, kesiapan 11 kecamatan, grafik, pin, dan tabel."""
    kecamatan_id = request.GET.get('kecamatan_id', '').strip()
    jenis_id = request.GET.get('jenis_id', '').strip()
    jenis_ids_raw = request.GET.get('jenis_ids', '').strip()
    kelas = request.GET.get('kelas', '').strip()
    akses_jalan = request.GET.get('akses_jalan', '').strip()
    bpjs = request.GET.get('bpjs', '').strip()
    igd = request.GET.get('igd', '').strip()
    kepemilikan = request.GET.get('kepemilikan', '').strip()

    qs = Faskes.objects.select_related('kecamatan', 'jenis_faskes').all()

    selected_kec = None
    if kecamatan_id.isdigit():
        selected_kec = Kecamatan.objects.filter(pk=int(kecamatan_id), regency_id=DEPOK_REGENCY_ID).first()
        if selected_kec:
            qs = qs.filter(kecamatan=selected_kec)

    if jenis_ids_raw == 'none':
        qs = qs.none()
    elif jenis_ids_raw:
        parsed_ids = [int(x) for x in jenis_ids_raw.split(',') if x.strip().isdigit()]
        if parsed_ids:
            qs = qs.filter(jenis_faskes_id__in=parsed_ids)
    elif jenis_id.isdigit():
        qs = qs.filter(jenis_faskes_id=int(jenis_id))

    if kelas:
        qs = qs.filter(kelas_faskes=kelas)

    if akses_jalan:
        qs = qs.filter(akses_jalan=akses_jalan)

    if bpjs == '1':
        qs = qs.filter(status_bpjs=True)
    elif bpjs == '0':
        qs = qs.filter(status_bpjs=False)
    elif bpjs == 'unknown':
        qs = qs.filter(status_bpjs__isnull=True)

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
    klinik_count = sum(1 for f in items if 'klinik' in f.jenis_faskes.nama.lower())
    bpjs_count = sum(1 for f in items if f.status_bpjs is True)
    bpjs_non_count = sum(1 for f in items if f.status_bpjs is False)
    bpjs_unknown_count = sum(1 for f in items if f.status_bpjs is None)
    bpjs_verified = bpjs_count + bpjs_non_count
    igd_count = sum(1 for f in items if f.igd_24_jam)
    jalan_raya_count = sum(1 for f in items if f.akses_jalan == 'Jalan Raya')
    jalan_sedang_count = sum(1 for f in items if f.akses_jalan == 'Sedang')
    pemerintah_items = [f for f in items if f.status_kepemilikan == 'Pemerintah']
    swasta_items = [f for f in items if f.status_kepemilikan != 'Pemerintah']
    pemerintah_count = len(pemerintah_items)
    swasta_count = len(swasta_items)

    rated_items = [f.rating for f in items if f.rating is not None]
    avg_rating = round(sum(rated_items) / len(rated_items), 2) if rated_items else 0.0
    total_reviews = sum(f.jml_review or 0 for f in items)
    pem_ratings = [f.rating for f in pemerintah_items if f.rating is not None]
    swa_ratings = [f.rating for f in swasta_items if f.rating is not None]
    avg_rating_pemerintah = round(sum(pem_ratings) / len(pem_ratings), 2) if pem_ratings else 0.0
    avg_rating_swasta = round(sum(swa_ratings) / len(swa_ratings), 2) if swa_ratings else 0.0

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
        k_kln = sum(1 for x in flist if 'klinik' in x.jenis_faskes.nama.lower())
        k_igd = sum(1 for x in flist if x.igd_24_jam)
        k_bpjs = sum(1 for x in flist if x.status_bpjs is True)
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
                'klinik_count': k_kln,
                'igd_count': k_igd,
                'bpjs_count': k_bpjs,
                'status': status,
            }
        )
    district_readiness.sort(key=lambda r: (-r['total'], r['name']))

    # Grafik 1: Sebaran 11 Kecamatan (default) atau Komposisi 5 Jenis Faskes (saat 1 kecamatan dipilih)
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

    if selected_kec:
        present_jenis = [j for j in jenis_summary if j['total'] > 0]
        bar_chart = {
            'title': f'Komposisi Jenis Faskes di Kec. {selected_kec.name}',
            'subtitle': 'Sebaran RS, Puskesmas, dan Klinik pada kecamatan terpilih',
            'labels': [j['nama'] for j in present_jenis],
            'values': [j['total'] for j in present_jenis],
        }
    else:
        counts_by_name = {r['kecamatan__name']: r['total'] for r in district_counts_qs}
        sorted_kecs = sorted(depok_kecs, key=lambda k: (-counts_by_name.get(k.name, 0), k.name))
        bar_chart = {
            'title': 'Sebaran Faskes di 11 Kecamatan Depok',
            'subtitle': 'Membandingkan total RS, Puskesmas, dan Klinik dari terpadat hingga terendah',
            'labels': [k.name for k in sorted_kecs],
            'values': [counts_by_name.get(k.name, 0) for k in sorted_kecs],
        }

    # 3 Intisari Temuan Dinamis untuk Presentasi & Laporan
    top_dist_name = district_counts_qs[0]['kecamatan__name'] if district_counts_qs else '-'
    top_dist_count = district_counts_qs[0]['total'] if district_counts_qs else 0
    bpjs_pct = round(bpjs_count / bpjs_verified * 100, 1) if bpjs_verified else 0.0
    igd_pct = round(igd_count / total * 100, 1) if total else 0.0
    jr_pct = round(jalan_raya_count / total * 100, 1) if total else 0.0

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
        rank_pos = next((idx + 1 for idx, r in enumerate(district_readiness) if r['id'] == selected_kec.id), '-')
        status_txt = sel_ready['status'] if sel_ready else '-'
        city_rated = [f.rating for f in all_faskes if f.rating is not None]
        city_avg_f = round(sum(city_rated) / len(city_rated), 2) if city_rated else 0.0
        cmp_txt = 'di atas' if avg_rating > city_avg_f else ('setara' if avg_rating == city_avg_f else 'di bawah')

        most_rev_f = max(items, key=lambda f: (f.jml_review or 0, f.rating or 0))
        rated_f_objs = [f for f in items if f.rating is not None]
        credible_rated = [f for f in rated_f_objs if (f.jml_review or 0) >= 50] or rated_f_objs
        best_f = max(credible_rated, key=lambda f: (f.rating, f.jml_review or 0)) if credible_rated else None
        non_bpjs_names = [f.nama for f in items if f.status_bpjs is False]

        if non_bpjs_names:
            listed = ', '.join(non_bpjs_names[:2]) + (f' (+{len(non_bpjs_names) - 2} lainnya)' if len(non_bpjs_names) > 2 else '')
            bpjs_kec_detail = f'Non-BPJS di sini ({len(non_bpjs_names)}): {listed}.'
        else:
            bpjs_kec_detail = f'Seluruh {bpjs_count} faskes tersaring di Kec. {selected_kec.name} menerima BPJS Kesehatan.'

        insights = [
            {
                'tag': f'Posisi Kec. {selected_kec.name}',
                'headline': f'Peringkat #{rank_pos} dari 11 kecamatan (Status RS: {status_txt})',
                'detail': f'Rata-rata rating {avg_rating:.2f} ({cmp_txt} rata-rata Depok {city_avg_f:.2f}); {rs_total} RS ({rsu_count} RSU, {rsk_count} RSK), {puskesmas_count} Puskesmas, {klinik_count} Klinik.',
            },
            {
                'tag': 'Faskes Paling Diulas',
                'headline': f'{most_rev_f.nama} ({(most_rev_f.jml_review or 0):,} ulasan, ★ {most_rev_f.rating})',
                'detail': (
                    f'Rating tertinggi di sini: {best_f.nama} (★ {best_f.rating}, {(best_f.jml_review or 0):,} ulasan).'
                    if best_f and best_f.id != most_rev_f.id
                    else f'Sekaligus memiliki rating tertinggi di kecamatan ini ({most_rev_f.jenis}, {most_rev_f.akses_jalan}).'
                ),
            },
            {
                'tag': 'Kepemilikan & Status BPJS',
                'headline': f'{swasta_count} Swasta vs {pemerintah_count} Pemerintah · {bpjs_pct:.0f}% BPJS',
                'detail': bpjs_kec_detail,
            },
        ]
    else:
        # Kartu 1: Pemerataan Rumah Sakit (1 topik, 1 kesimpulan jelas)
        tanpa_rs_label = ', '.join(kecamatan_tanpa_rs) if kecamatan_tanpa_rs else 'Tidak ada'
        tanpa_rs_rows = [r for r in district_readiness if r['rs_count'] == 0]
        if tanpa_rs_rows:
            most_vuln = min(tanpa_rs_rows, key=lambda r: (r['igd_count'], r['total']))
            rs_headline = f'Belum merata: {tanpa_rs_label} belum punya RS'
            rs_detail = (
                f'Terbanyak di {top_dist_name} ({top_dist_count} faskes), sedangkan {most_vuln["name"]} paling terbatas '
                f'(0 RS dan baru {most_vuln["igd_count"]} dari {most_vuln["total"]} faskes buka 24 jam).'
            )
        else:
            rs_headline = f'Seluruh kecamatan sudah memiliki Rumah Sakit'
            rs_detail = f'Jumlah terbanyak berada di {top_dist_name} ({top_dist_count} faskes).'

        # Kartu 2: Pola Lokasi Jalan (1 topik saja, jangan dicampur jam buka)
        rs_items_f = [f for f in items if 'rs ' in f.jenis_faskes.nama.lower()]
        pkm_items_f = [f for f in items if f.jenis_faskes.nama == 'Puskesmas']
        if rs_items_f and pkm_items_f:
            rs_jr_pct = round(sum(1 for f in rs_items_f if f.akses_jalan == 'Jalan Raya') / len(rs_items_f) * 100)
            pkm_sd_pct = round(sum(1 for f in pkm_items_f if f.akses_jalan == 'Sedang') / len(pkm_items_f) * 100)
            road_headline = 'RS terpusat di Jalan Raya, Puskesmas di permukiman'
            road_detail = f'{rs_jr_pct}% RS berdiri di koridor Jalan Raya untuk akses kendaraan/ambulans, sedangkan {pkm_sd_pct}% Puskesmas masuk permukiman warga.'
        else:
            road_headline = f'{jalan_raya_count} di Jalan Raya, {jalan_sedang_count} di jalan permukiman'
            road_detail = f'Sebanyak {jr_pct:.1f}% faskes tersaring berada di koridor jalan utama agar mudah dijangkau kendaraan.'

        # Kartu 3: Cakupan BPJS (1 topik saja, jangan dicampur rating)
        rs_non_bpjs = sum(1 for f in items if f.status_bpjs is False and 'rs ' in f.jenis_faskes.nama.lower())
        kln_non_bpjs = sum(1 for f in items if f.status_bpjs is False and 'klinik' in f.jenis_faskes.nama.lower())
        if bpjs_non_count == 0 and bpjs_unknown_count == 0:
            bpjs_headline = f'Seluruh faskes tersaring ({bpjs_count}) menerima BPJS'
            bpjs_detail = 'Tidak ada faskes non-BPJS pada kombinasi filter yang sedang aktif.'
        else:
            bpjs_headline = f'Mayoritas melayani BPJS ({bpjs_pct:.1f}%), {bpjs_non_count} non-BPJS'
            parts = []
            if rs_non_bpjs:
                parts.append(f'{rs_non_bpjs} RS')
            if kln_non_bpjs:
                parts.append(f'{kln_non_bpjs} klinik')
            non_desc = ' dan '.join(parts) if parts else f'{bpjs_non_count} faskes'
            full_bpjs_kecs = [r['name'] for r in district_readiness if r['total'] > 0 and r['bpjs_count'] == r['total']]
            bpjs_detail = (
                f'Faskes non-BPJS terdiri dari {non_desc}; {len(full_bpjs_kecs)} kecamatan sudah 100% BPJS.'
                if len(items) == len(all_faskes)
                else f'Dari {total} faskes tersaring, {bpjs_count} menerima BPJS dan {non_desc} berstatus non-BPJS.'
            )

        insights = [
            {
                'tag': 'Pemerataan Rumah Sakit',
                'headline': rs_headline,
                'detail': rs_detail,
            },
            {
                'tag': 'Pola Akses Jalan',
                'headline': road_headline,
                'detail': road_detail,
            },
            {
                'tag': 'Cakupan BPJS',
                'headline': bpjs_headline,
                'detail': bpjs_detail,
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
            'rating': f.rating,
            'jml_review': f.jml_review or 0,
            'akses_jalan': f.akses_jalan or '-',
            'kelas_jalan_osm': f.kelas_jalan_osm or '',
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
                'klinik_count': klinik_count,
                'bpjs_count': bpjs_count,
                'bpjs_non_count': bpjs_non_count,
                'bpjs_unknown_count': bpjs_unknown_count,
                'bpjs_pct': bpjs_pct,
                'igd_count': igd_count,
                'igd_pct': igd_pct,
                'jalan_raya_count': jalan_raya_count,
                'jalan_sedang_count': jalan_sedang_count,
                'jr_pct': jr_pct,
                'avg_rating': avg_rating,
                'total_reviews': total_reviews,
                'avg_rating_pemerintah': avg_rating_pemerintah,
                'avg_rating_swasta': avg_rating_swasta,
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
    akses_jalan = str(payload.get('akses_jalan', 'Sedang')).strip()[:30] or 'Sedang'
    sumber_referensi = str(payload.get('sumber_referensi', 'Input Dashboard WebGIS')).strip()[:200] or 'Input Dashboard WebGIS'

    # Rating & review opsional
    rating = None
    rating_raw = str(payload.get('rating', '')).replace(',', '.').strip()
    if rating_raw:
        try:
            rating = round(float(rating_raw), 2)
        except ValueError:
            return None, 'Rating harus berupa angka antara 1.0 sampai 5.0.'
        if not (1.0 <= rating <= 5.0):
            return None, 'Rating harus berada di antara 1.0 sampai 5.0.'

    jml_review = 0
    rev_raw = str(payload.get('jml_review', '')).strip()
    if rev_raw:
        try:
            jml_review = max(0, int(rev_raw))
        except ValueError:
            return None, 'Jumlah review harus berupa bilangan bulat.'

    def _as_bool(v):
        if isinstance(v, bool):
            return v
        return str(v).strip().lower() in ('1', 'true', 'ya', 'yes', 'on')

    def _as_nullable_bool(v):
        if v is None:
            return None
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in ('1', 'true', 'ya', 'yes', 'on'):
            return True
        if s in ('0', 'false', 'tidak', 'no'):
            return False
        return None

    return {
        'nama': nama,
        'jenis_faskes': jenis_obj,
        'kecamatan': kecamatan_obj,
        'kelas_faskes': kelas_faskes,
        'status_kepemilikan': status_kepemilikan,
        'alamat': alamat,
        'latitude': latitude,
        'longitude': longitude,
        'status_bpjs': _as_nullable_bool(payload.get('status_bpjs', '1')),
        'igd_24_jam': _as_bool(payload.get('igd_24_jam', False)),
        'rating': rating,
        'jml_review': jml_review,
        'akses_jalan': akses_jalan,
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
