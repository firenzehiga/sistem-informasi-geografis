import csv
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from petaindonesia.models import Faskes, JenisFaskes, Kecamatan

DEPOK_REGENCY_ID = 3276
DEFAULT_XLSX = Path(settings.BASE_DIR).parent / 'Data_Faskes_Depok_Final.xlsx'


def _to_nullable_bool(val: str):
    s = str(val or '').strip().lower()
    if s in ('ya', 'yes', 'true', '1', 'sudah'):
        return True
    if s in ('tidak', 'no', 'false', '0', 'belum'):
        return False
    return None


def _to_float(val: str):
    s = str(val or '').strip().replace(',', '.')
    if not s:
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _to_int(val: str) -> int:
    s = re.sub(r'\.0$', '', str(val or '').strip())
    digits = re.sub(r'[^0-9]', '', s)
    return int(digits) if digits else 0


def _read_xlsx_sheet1(xlsx_path: Path) -> list[dict]:
    """Membaca Tab 1 (Data_Faskes_Final) dari berkas .xlsx dengan Python stdlib tanpa dependency eksternal."""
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
            cells = {}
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
        raise CommandError(f'Berkas Excel kosong: {xlsx_path}')
    headers = [str(h).strip() for h in raw_rows[0]]
    return [
        dict(zip(headers, r + [''] * max(0, len(headers) - len(r))))
        for r in raw_rows[1:]
    ]


def _read_rows(file_path: Path) -> list[dict]:
    if file_path.suffix.lower() == '.xlsx':
        return _read_xlsx_sheet1(file_path)
    raw_text = file_path.read_text(encoding='utf-8-sig')
    lines = raw_text.splitlines()
    if not lines:
        raise CommandError('Berkas CSV kosong.')
    delim = ';' if lines[0].count(';') > lines[0].count(',') else ','
    return list(csv.DictReader(lines, delimiter=delim))


class Command(BaseCommand):
    help = (
        'Mengimpor data Fasilitas Kesehatan Kota Depok dari Data_Faskes_Depok_Final.xlsx (atau CSV), '
        'memvalidasi koordinat terhadap 11 poligon PostGIS Kota Depok (ST_Contains), '
        'lalu menyimpan ke tabel jenis_faskes & faskes secara atomik.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            dest='data_file',
            default=str(DEFAULT_XLSX),
            help='Path menuju berkas .xlsx atau .csv Faskes Kota Depok.',
        )

    def handle(self, *args, **options):
        data_path = Path(options['data_file'])
        if not data_path.is_file():
            raise CommandError(f'Berkas data Faskes tidak ditemukan: {data_path}')

        depok_kecs = list(
            Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID, batas_wilayah__isnull=False).order_by('id')
        )
        if len(depok_kecs) != 11:
            raise CommandError(
                f'Poligon PostGIS Kota Depok belum lengkap ({len(depok_kecs)}/11). '
                'Jalankan manage.py populate_kecamatan_geom --wilayah depok terlebih dahulu.'
            )

        rows = _read_rows(data_path)
        cleaned = []
        skipped = []
        for idx, r in enumerate(rows, start=2):
            nama = str(r.get('nama') or '').strip()[:120]
            if not nama:
                skipped.append((idx, '(kosong)', 'nama_kosong'))
                continue

            lat_s = str(r.get('latitude') or '').strip().replace(',', '.')
            lng_s = str(r.get('longitude') or '').strip().replace(',', '.')
            try:
                lat = round(float(lat_s), 6)
                lng = round(float(lng_s), 6)
            except ValueError:
                skipped.append((idx, nama, 'koordinat_tidak_valid'))
                continue

            pt = Point(lng, lat, srid=4326)
            kec = next((k for k in depok_kecs if k.batas_wilayah.contains(pt)), None)
            if kec is None:
                skipped.append((idx, nama, f'di_luar_poligon_depok ({lat}, {lng})'))
                continue

            jenis = str(r.get('jenis_faskes') or 'Puskesmas').strip()[:50]
            kelas = str(r.get('kelas_faskes') or 'FKTP').strip()[:20]
            milik = str(r.get('status_kepemilikan') or 'Pemerintah').strip()[:30]
            alamat = str(r.get('alamat') or '').strip()
            bpjs = _to_nullable_bool(r.get('status_bpjs', ''))
            igd = bool(_to_nullable_bool(r.get('igd_24_jam', 'Tidak')))
            rating = _to_float(r.get('rating', ''))
            jml_review = _to_int(r.get('jml_review', '0'))
            akses_jalan = str(r.get('akses_jalan') or '').strip()[:30]
            kelas_jalan_osm = str(r.get('kelas_jalan_osm') or '').strip()[:120]
            sumber = str(r.get('sumber_referensi') or 'Dinkes Kota Depok').strip()[:200]

            cleaned.append(
                {
                    'nama': nama,
                    'jenis': jenis,
                    'kelas_faskes': kelas,
                    'status_kepemilikan': milik,
                    'kecamatan': kec,
                    'alamat': alamat,
                    'latitude': lat,
                    'longitude': lng,
                    'status_bpjs': bpjs,
                    'igd_24_jam': igd,
                    'rating': rating,
                    'jml_review': jml_review,
                    'akses_jalan': akses_jalan,
                    'kelas_jalan_osm': kelas_jalan_osm,
                    'sumber_referensi': sumber,
                    'lokasi_geometry': pt,
                }
            )

        if not cleaned:
            raise CommandError('Tidak ada baris Faskes valid untuk diimpor.')

        with transaction.atomic():
            Faskes.objects.all().delete()
            JenisFaskes.objects.all().delete()

            preferred_order = ['RS Umum', 'RS Khusus', 'Puskesmas', 'Klinik Utama', 'Klinik Pratama']
            unique_jenis = sorted(
                {rec['jenis'] for rec in cleaned},
                key=lambda x: (preferred_order.index(x) if x in preferred_order else 99, x),
            )
            jenis_map = {jname: JenisFaskes.objects.create(nama=jname) for jname in unique_jenis}

            objs = [
                Faskes(
                    nama=rec['nama'],
                    jenis_faskes=jenis_map[rec['jenis']],
                    kecamatan=rec['kecamatan'],
                    kelas_faskes=rec['kelas_faskes'],
                    status_kepemilikan=rec['status_kepemilikan'],
                    alamat=rec['alamat'],
                    latitude=rec['latitude'],
                    longitude=rec['longitude'],
                    status_bpjs=rec['status_bpjs'],
                    igd_24_jam=rec['igd_24_jam'],
                    rating=rec['rating'],
                    jml_review=rec['jml_review'],
                    akses_jalan=rec['akses_jalan'],
                    kelas_jalan_osm=rec['kelas_jalan_osm'],
                    sumber_referensi=rec['sumber_referensi'],
                    lokasi_geometry=rec['lokasi_geometry'],
                )
                for rec in cleaned
            ]
            Faskes.objects.bulk_create(objs)

        kec_counts = Counter(r['kecamatan'].name for r in cleaned)
        jenis_counts = Counter(r['jenis'] for r in cleaned)
        jalan_counts = Counter(r['akses_jalan'] for r in cleaned)
        bpjs_counts = Counter('Ya' if r['status_bpjs'] is True else ('Tidak' if r['status_bpjs'] is False else 'Belum Dicek') for r in cleaned)
        self.stdout.write(self.style.SUCCESS(
            f'Berhasil mengimpor {len(jenis_map)} jenis faskes dan {len(objs)} Faskes Kota Depok ke PostGIS.'
        ))
        self.stdout.write(f'Komposisi jenis : {dict(jenis_counts)}')
        self.stdout.write(f'Akses jalan     : {dict(jalan_counts)}')
        self.stdout.write(f'Status BPJS     : {dict(bpjs_counts)}')
        self.stdout.write(f'Sebaran wilayah : {dict(sorted(kec_counts.items()))}')
        if skipped:
            self.stdout.write(self.style.WARNING(f'Baris dilewati ({len(skipped)}): {skipped}'))
