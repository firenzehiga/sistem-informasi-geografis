# 🌐 WebGIS dengan Python Web Django Framework

Repositori ini memuat implementasi proyek **WebGIS (Web Geographic Information System)** berbasis framework **Django (MVT Architecture)**, **GeoDjango + PostgreSQL/PostGIS**, **Leaflet.js**, **MapLibre GL JS**, **ApexCharts**, dan **Metronic v9.4.2 Demo 1** untuk mata kuliah **Sistem Informasi Geografis (SIG) - Semester 7**, STT Terpadu Nurul Fikri.

Proyek ini mencakup seluruh materi praktikum (**Pertemuan 10–13**) hingga **Dashboard WebGIS Project 2** yang memadukan **Analisis UMKM Coffee Shop Depok (`190` kedai, K-Means++ 3-fitur `Silhouette 0,3737`)**, **Analisis Pemerataan & Aksesibilitas Faskes Kota Depok (`124` faskes teraudit: `27` RS, `38` Puskesmas, `59` Klinik)**, **Analisis Wilayah Indonesia Praktikum 13**, **Pencari Lokasi & Rute Jalan Riil (OSRM + Nominatim)**, serta **CRUD langsung di dashboard**.

---

## 🚀 Fitur dan Modul Aplikasi

Proyek ini dibangun secara modular menggunakan 1 Django Project (`webumkm`) dan 3 Django Apps (`dashboard`, `petaindonesia`, dan `gempabumi`):

| Endpoint URL | Modul / App | Materi / Peran | Deskripsi Fitur & Fungsionalitas |
|:---|:---|:---|:---|
| `/` | `petaindonesia` | Portal Utama WebGIS | **Landing Page Editorial Atlas**: Beranda interaktif dengan statistik langsung dari PostGIS, pratinjau peta Nusantara & 11 poligon Kota Depok, serta navigasi ke Dashboard WebGIS dan arsip praktikum. |
| `/dashboard/` | `dashboard` | Project 2 — Modul Wajib UMKM | **Dashboard Analisis UMKM Coffee Shop Depok (`190` kedai):** 4 KPI + **Ringkasan Data**, filter serempak tepat di atas peta (**multi-checkbox Klaster K-Means** + **Active Filter Chips** `×`), segmentasi 3-fitur (`K0 Kafe Premium`, `K1 Kafe Menengah Favorit`, `K2 Kedai Ekonomis & Rintisan`, Silhouette `0,3737`), peta choropleth 4 kelas / 11 wilayah, 2 grafik sinkron, tabel ber-pagination, **CRUD langsung** (`ST_Contains` & hitung ulang K-Means++), dan **Accordion Metodologi**. |
| `/dashboard/faskes/` | `dashboard` | Project 2 — Topik Mandiri Faskes | **Dashboard Analisis Faskes Kota Depok (`124` faskes teraudit: `22` RSU, `5` RSK, `38` Puskesmas, `2` Klinik Utama, `57` Klinik Pratama):** 4 KPI + **Ringkasan Data** (termasuk peringkat kecamatan, faskes paling diulas, & non-BPJS), filter tepat di atas peta (**multi-checkbox 5 Jenis Pin** + **Akses Jalan OSM** + **BPJS 100% terverifikasi** + **Active Filter Chips** `×`), peta status RS + **Mode Uji Radius `1–8 km`** (RS & 24 Jam terdekat), grafik sinkron, tabel sortable, **CRUD langsung**, dan **Accordion Metodologi**. |
| `/dashboard/wilayah/` | `dashboard` | Praktikum 13 | **Dashboard Analisis Wilayah Indonesia:** filter bertingkat Provinsi → Kabupaten/Kota (`34 / 514 / 7.071`), tombol pintas **`Fokus Kota Depok`**, 3 KPI dinamis, grafik Top 10 horizontal, peta marker bertingkat, tabel *Wilayah Induk* & *Ibu Kota Provinsi*, serta **Accordion Metodologi**. |
| `/dashboard/rute/` | `dashboard` | Modul Pelengkap Aksesibilitas | **Pencari Lokasi & Rute Akses Depok (MapLibre GL JS + CARTO Vector + OSRM + Nominatim):** 3 mode peta GPU WebGL — **Direktori Lokasi** (`124` Faskes & `190` Coffee Shop), **Rute & Waktu Tempuh** (titik asal tetap **Kampus A & B STT-NF**, pencarian alamat **Nominatim**, 3 lokasi terdekat, rute jalan riil OSRM + perbandingan garis lurus Haversine / Rasio Kelokan Jalan), dan **Sebaran Wilayah** (gelembung proporsional 11 kecamatan). |
| `/welcome/` | `petaindonesia` | Pertemuan 10 (Slide 9) | Endpoint verifikasi awal arsitektur MVT (*Model-View-Template*) dan perutean URL Django. |
| `/petasatu/` | `petaindonesia` | Pertemuan 10 (Slide 10) | **Peta Dasar Indonesia**: Integrasi Leaflet.js, batas wilayah nusantara, switcher OSM & Esri Satellite, marker DKI Jakarta, dan pendeteksi koordinat klik. |
| `/petadua/` | `petaindonesia` | Pertemuan 10 (Slide 11) | **Praktikum Mandiri 1 (Peta Jabodetabek)**: Pemetaan 5 kota metropolitan dengan panel kontrol *Pilih Kota* dan animasi `flyTo`. |
| `/petatiga/` | `petaindonesia` | Pertemuan 11 (Slide 6, 8, 9) | **Peta Geometri Dasar, GeoJSON & Provider Basemap (Depok)**: Latihan `L.marker`, `L.circle`, `L.polygon`, GeoJSON Kampus STT-NF, dan 4 basemap provider. |
| `/gempabumi/` | `gempabumi` | Pertemuan 10 (Slide 12) | **Praktikum Mandiri 2 (Monitoring Gempa Real-time BMKG)**: API resmi BMKG + *offline fallback*, *CircleMarker* berbasis kedalaman & magnitudo, serta sidebar dua arah. |
| `/petaindonesia/provinsi/` | `petaindonesia` | Pertemuan 11 (Slide 11) | **Peta 34 Provinsi Indonesia**: Pemuatan `provinces.json`, pencarian real-time, dan muat dinamis poligon GeoJSON per provinsi. *(Shortcut: `/provinsi/`)* |
| `/petaindonesia/petani_jawa/` | `petaindonesia` | Pertemuan 11 (Slide 12-13) | **Peta Tematik Choropleth Petani Jawa**: 6 poligon provinsi Jawa + data BPS 2024 dengan 5 metrik pewarnaan dinamis. *(Shortcut: `/petani_jawa/`)* |
| `/admin/` | `petaindonesia` | PostgreSQL & GeoDjango Admin | **Panel Admin PostGIS (`dbwebgis`)**: Manajemen `Provinsi` (`34`), `Kabkota` (`514`), `Kecamatan` (`7.071`, 11 poligon Depok), `KategoriUmkm` (`12`), `Umkm` (`190`), `JenisFaskes` (`5`), dan `Faskes` (`124`). |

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
python manage.py populate_kecamatan_geom --wilayah depok
python manage.py import_umkm_depok
python manage.py import_faskes_depok
python manage.py createsuperuser
python manage.py runserver
```

Akses aplikasi pada peramban melalui URL:
- **Portal Beranda Utama**: [http://localhost:8000/](http://localhost:8000/)
- **Dashboard WebGIS — UMKM Coffee Shop Depok (K-Means & CRUD)**: [http://localhost:8000/dashboard/](http://localhost:8000/dashboard/)
- **Dashboard WebGIS — Faskes Kota Depok (124 Faskes Teraudit, Uji Radius & CRUD)**: [http://localhost:8000/dashboard/faskes/](http://localhost:8000/dashboard/faskes/)
- **Dashboard WebGIS — Analisis Wilayah Indonesia (Praktikum 13)**: [http://localhost:8000/dashboard/wilayah/](http://localhost:8000/dashboard/wilayah/)
- **Dashboard WebGIS — Pencari Lokasi & Rute Akses Depok (OSRM & Nominatim)**: [http://localhost:8000/dashboard/rute/](http://localhost:8000/dashboard/rute/)
- **Arsip Peta Praktikum 10 & 11**: `/petasatu/`, `/petadua/`, `/petatiga/`, `/gempabumi/`, `/petaindonesia/provinsi/`, `/petaindonesia/petani_jawa/`

---

## 🙏 Kredit & Sumber Data
- **Data Spasial Batas Wilayah Provinsi (GeoJSON)**: [Yusuf Syaifudin (@yusufsyaifudin/wilayah-indonesia)](https://github.com/yusufsyaifudin/wilayah-indonesia).
- **Poligon 11 Kecamatan Kota Depok (Dissolve Kelurahan)**: [JfrAziz/indonesia-district](https://github.com/JfrAziz/indonesia-district).
- **Data Fasilitas Kesehatan Kota Depok (`124` Faskes Teraudit, `Data_Faskes_Depok_Final.xlsx`)**: Dinas Kesehatan Kota Depok (`dinkes.depok.go.id`), SIRS Online Kementerian Kesehatan RI (`sirs.kemkes.go.id`), pemetaan klinik kelompok, audit Google Maps (Scrape.ly), serta klasifikasi jalan publik OpenStreetMap (Overpass).
- **Routing & Geocoding (`/dashboard/rute/`)**: OSRM (*Open Source Routing Machine*), OpenStreetMap Nominatim, CARTO Positron / Dark Matter, dan MapLibre GL JS.
- **Data UMKM Coffee Shop Kota Depok**: Survei kolaboratif kelas SIG STT-NF (Google Maps, 239 baris mentah → 190 titik valid Depok).
- **Data Gempa Bumi & Statistik Pertanian**: BMKG & BPS Republik Indonesia.

---

## 👨‍💻 Pengembang
- **Nama**: Firenze Higa
- **Institusi**: Sekolah Tinggi Teknologi Terpadu Nurul Fikri (STT-NF)
- **Mata Kuliah**: Sistem Informasi Geografis (SIG) - Semester 7
