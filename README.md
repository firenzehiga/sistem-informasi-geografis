# 🌐 WebGIS dengan Python Web Django Framework

Repositori ini memuat implementasi proyek **WebGIS (Web Geographic Information System)** berbasis framework **Django (MVT Architecture)** dan pustaka pemetaan client-side **Leaflet.js** untuk mata kuliah **Sistem Informasi Geografis (SIG) - Semester 7**, STT Terpadu Nurul Fikri.

Proyek ini mencakup materi praktikum **Pertemuan 10 (Dasar WebGIS & Integrasi API Gempa BMKG)** dan **Pertemuan 11 (Visualisasi Data Spasial GeoJSON & Peta Tematik Choropleth)**.

---

## 🚀 Fitur dan Modul Aplikasi

Proyek ini dibangun secara modular menggunakan 1 Django Project (`webumkm`) dan 2 Django Apps (`petaindonesia` dan `gempabumi`):

| Endpoint URL | Modul / App | Materi Perkuliahan | Deskripsi Fitur & Fungsionalitas |
|:---|:---|:---|:---|
| `/` | `petaindonesia` | Portal Utama WebGIS | **Landing Page Navigasi WebGIS**: Halaman beranda interaktif dengan pratinjau peta Leaflet langsung (4+ titik pintas), filter materi Pertemuan 10/11, pencarian modul *real-time*, ringkasan arsitektur Django MVT, dan tautan navigasi dua arah ke seluruh peta. |
| `/welcome/` | `petaindonesia` | Pertemuan 10 (Slide 9) | Endpoint verifikasi awal arsitektur MVT (*Model-View-Template*) dan perutean URL Django. |
| `/petasatu/` | `petaindonesia` | Pertemuan 10 (Slide 10) | **Peta Dasar Indonesia**: Integrasi Leaflet.js v1.9.4, batas wilayah nusantara (*bounds*), kontrol pengalih layer (*OpenStreetMap* & *Esri Satellite*), marker DKI Jakarta, skala metrik, serta pendeteksi koordinat interaktif saat peta diklik. |
| `/petadua/` | `petaindonesia` | Pertemuan 10 (Slide 11) | **Praktikum Mandiri 1 (Peta Jabodetabek)**: Pemetaan 5 kota metropolitan (Jakarta, Bogor, Depok, Tangerang, Bekasi) dengan *marker* berlabel permanen (*tooltip*), *featureGroup fitBounds*, dan **panel kontrol UI "Pilih kota"** dengan animasi kamera (*smooth flyTo*). |
| `/petatiga/` | `petaindonesia` | Pertemuan 11 (Slide 6, 8, 9) | **Peta Geometri Dasar, GeoJSON & Provider Basemap (Depok)**: Gabungan latihan `L.marker`, `L.circle` (radius 500 m), `L.polygon`, *standalone popup*, serta pemuatan objek **GeoJSON Point** (*Kampus A & Kampus B STT-NF*) di area Depok / Lenteng Agung dengan 4 pilihan basemap provider (*OpenStreetMap*, *Esri WorldStreetMap*, *Esri WorldTopoMap*, & *Citra Satelit*). |
| `/gempabumi/` | `gempabumi` | Pertemuan 10 (Slide 12) | **Praktikum Mandiri 2 (Monitoring Gempa Real-time BMKG)**: Menarik data 15 gempa terkini M 5.0+ dari API resmi BMKG secara *live* (dengan proteksi *offline fallback* otomatis), visualisasi *CircleMarker* berbasis kedalaman (Merah < 70 km, Kuning 70–300 km, Hijau > 300 km), ukuran radius proporsional magnitudo, legenda kartografi, serta bilah sisi (*sidebar*) interaktif dua arah. |
| `/petaindonesia/provinsi/` | `petaindonesia` | Pertemuan 11 (Slide 11) | **Praktikum Terpandu (Peta 34 Provinsi Indonesia)**: Pemuatan data spasial koordinat `provinces.json` secara asinkron (`fetch`), sebaran 34 marker provinsi di nusantara, **kolom pencarian teks real-time** pada sidebar, serta **muat dinamis poligon GeoJSON (`province/*.geojson`) & zoom fokus** saat marker/sidebar provinsi diklik. *(Shortcut: `/provinsi/`)* |
| `/petaindonesia/petani_jawa/` | `petaindonesia` | Pertemuan 11 (Slide 12-13) | **Praktikum Mandiri (Peta Tematik Choropleth Petani Jawa)**: Integrasi 6 berkas poligon GeoJSON Jawa (`31.geojson` s/d `36.geojson`) dengan data statistik pertanian BPS 2024 (`petani_jawa.json`). Dilengkapi **filter 5 metrik pewarnaan dinamis** (Kepadatan Penduduk, Jumlah Petani, Luas Panen Padi, Populasi, Luas Wilayah), kartu info statistik interaktif (*hover/click*), serta legenda adaptif. *(Shortcut: `/petani_jawa/`)* |
| `/admin/` | `petaindonesia` | Pertemuan 12+ (PostgreSQL & GeoDjango) | **Panel CRUD & Spasial PostGIS (`dbwebgis`)**: Koneksi GeoDjango PostGIS (`psycopg2-binary` + GDAL/GEOS), manajemen **34 Provinsi** (`PointField` & `MultiPolygonField` + `GISModelAdmin`), **514 Kabupaten/Kota**, **7.071 Kecamatan**, serta **Kategori UMKM (`kategori_umkm`) & Data UMKM (`umkm`)** lengkap dengan relasi *ForeignKey*, widget peta OpenLayers, filter kategori/klaster, dan *autocomplete* wilayah. |

---

## 🛠️ Struktur Direktori Proyek

```text
Project_WebGIS/
├── requirements.txt            # Dependensi pustaka Python
├── .gitignore                  # Berkas pengabaian Git (venv, cache, db)
├── README.md                   # Dokumentasi proyek lengkap
├── peta-indonesia.html         # Berkas template referensi Slide 10
├── gempaterkini.json           # Berkas data referensi BMKG Slide 12
│
└── webumkm/                    # Django Project Root (Outer Container)
    ├── manage.py               # Skrip manajemen baris perintah Django
    │
    ├── webumkm/                # Ruang Konfigurasi Pusat (Settings & Root URLs)
    │   ├── settings.py         # Pengaturan global, PostGIS/GDAL/GEOS, STATICFILES_DIRS, & SECURE_REFERRER_POLICY
    │   ├── urls.py             # Root URL dispatcher & static files serving
    │   ├── asgi.py
    │   └── wsgi.py
    │
    ├── static/                 # Direktori Aset Statis Publik (Pertemuan 11)
    │   └── json/
    │       ├── province/       # 34 GeoJSON batas wilayah per provinsi (11.geojson s/d 94.geojson)
    │       ├── provinces.json  # Data koordinat GPS 34 provinsi se-Indonesia
    │       ├── petani_jawa.json # Data non-spasial statistik petani & lahan (BPS 2024)
    │       ├── 31.geojson      # Poligon batas wilayah DKI Jakarta
    │       ├── 32.geojson      # Poligon batas wilayah Jawa Barat
    │       ├── 33.geojson      # Poligon batas wilayah Jawa Tengah
    │       ├── 34.geojson      # Poligon batas wilayah DI Yogyakarta
    │       ├── 35.geojson      # Poligon batas wilayah Jawa Timur
    │       └── 36.geojson      # Poligon batas wilayah Banten
    │
    ├── petaindonesia/          # App 1: Pemetaan Wilayah, Provinsi & Tematik Jawa
    │   ├── management/commands/
    │   │   └── populate_provinsi_geom.py # Command pengisian batas_wilayah (34 GeoJSON) & lokasi_geometry
    │   ├── migrations/         # Skema migrasi DB (0001 s.d. 0005 PostGIS & UMKM)
    │   ├── templates/petaindonesia/
    │   │   ├── landing.html    # Portal Landing Page & Hub Navigasi WebGIS
    │   │   ├── petasatu.html   # Template Peta Indonesia
    │   │   ├── petadua.html    # Template Peta Jabodetabek + Panel Pilih Kota
    │   │   ├── petatiga.html   # Template Geometri Dasar, GeoJSON & Basemap (Depok)
    │   │   ├── peta_provinsi.html # Template Peta 34 Provinsi + Sidebar Search
    │   │   └── petani_jawa.html   # Template Peta Tematik Choropleth Jawa
    │   ├── models.py           # Model Provinsi (PostGIS), Kabkota, Kecamatan, KategoriUmkm & Umkm
    │   ├── admin.py            # GISModelAdmin (Provinsi, Umkm) & ModelAdmin (Kabkota, Kecamatan, KategoriUmkm)
    │   ├── views.py
    │   ├── view_peta.py        # Controller modular render peta Leaflet
    │   └── urls.py
    │
    └── gempabumi/              # App 2: Pemantauan Gempa Real-time BMKG
        ├── data/
        │   └── gempaterkini.json # Berkas cadangan lokal (Offline Fallback)
        ├── templates/gempabumi/
        │   └── gempaterkini.html # Template Peta Gempa + Sidebar
        ├── views.py            # Controller konsumsi API BMKG & klasifikasi spasial
        └── urls.py
```

---

## ⚙️ Panduan Instalasi & Menjalankan Proyek

### 1. Kloning Repositori & Pindah ke Branch `webgis`
```bash
git clone https://github.com/firenzehiga/sistem-informasi-geografis.git
cd sistem-informasi-geografis
git checkout webgis
```

### 2. Buat dan Aktifkan Virtual Environment
```bash
# Windows (PowerShell)
python -m venv webgis
.\webgis\Scripts\activate

# Linux / macOS
python3 -m venv webgis
source webgis/bin/activate
```

### 3. Pasang Dependensi & Siapkan `.env` Database PostgreSQL
```bash
pip install -r requirements.txt
```
Buat database `dbwebgis` di PostgreSQL (aktifkan ekstensi `CREATE EXTENSION postgis;`), salin `webumkm/.env.example` menjadi `webumkm/.env` dan isi `DB_PASSWORD`, lalu jalankan migrasi serta pengisian geometri provinsi:
```bash
cd webumkm
python manage.py migrate
python manage.py populate_provinsi_geom --with-lokasi
python manage.py createsuperuser
python manage.py runserver
```

Akses aplikasi pada peramban melalui URL:
- **Portal Landing Page Utama**: [http://localhost:8000/](http://localhost:8000/)
- **Peta Dasar Indonesia (Pertemuan 10)**: [http://localhost:8000/petasatu/](http://localhost:8000/petasatu/)
- **Peta Interaktif Jabodetabek (Pertemuan 10)**: [http://localhost:8000/petadua/](http://localhost:8000/petadua/)
- **Peta Geometri, GeoJSON STT-NF & Provider Basemap Depok (Pertemuan 11)**: [http://localhost:8000/petatiga/](http://localhost:8000/petatiga/)
- **Monitoring Gempa Real-time BMKG (Pertemuan 10)**: [http://localhost:8000/gempabumi/](http://localhost:8000/gempabumi/)
- **Peta 34 Provinsi Indonesia (Pertemuan 11)**: [http://localhost:8000/petaindonesia/provinsi/](http://localhost:8000/petaindonesia/provinsi/)
- **Peta Tematik Choropleth Petani Jawa (Pertemuan 11)**: [http://localhost:8000/petaindonesia/petani_jawa/](http://localhost:8000/petaindonesia/petani_jawa/)

---

## 🙏 Kredit & Sumber Data
- **Data Spasial Batas Wilayah (GeoJSON)**: Menggunakan data batas wilayah administratif Indonesia yang disediakan oleh [Yusuf Syaifudin (@yusufsyaifudin/wilayah-indonesia)](https://github.com/yusufsyaifudin/wilayah-indonesia).
- **Data Gempa Bumi Real-time**: Badan Meteorologi, Klimatologi, dan Geofisika (BMKG) Republik Indonesia.
- **Data Statistik Pertanian**: Badan Pusat Statistik (BPS) Republik Indonesia.

---

## 👨‍💻 Pengembang
- **Nama**: Firenze Higa
- **Institusi**: Sekolah Tinggi Teknologi Terpadu Nurul Fikri (STT-NF)
- **Mata Kuliah**: Sistem Informasi Geografis (SIG) - Semester 7
