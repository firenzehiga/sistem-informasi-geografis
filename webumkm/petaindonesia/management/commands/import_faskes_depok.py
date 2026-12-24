import csv
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from petaindonesia.models import Faskes, JenisFaskes, Kecamatan

DEPOK_REGENCY_ID = 3276
DEFAULT_CSV = Path(settings.BASE_DIR).parent / 'Faskes_Depok_Draft.csv'


def _to_bool(val: str) -> bool:
    return str(val or '').strip().lower() in ('ya', 'yes', 'true', '1', 'sudah')


class Command(BaseCommand):
    help = (
        'Mengimpor data Fasilitas Kesehatan Kota Depok dari Faskes_Depok_Draft.csv, '
        'memvalidasi koordinat terhadap 11 poligon PostGIS Kota Depok (ST_Contains), '
        'lalu menyimpan ke tabel jenis_faskes & faskes secara atomik.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            dest='csv_file',
            default=str(DEFAULT_CSV),
            help='Path menuju berkas CSV Faskes Kota Depok.',
        )

    def handle(self, *args, **options):
        csv_path = Path(options['csv_file'])
        if not csv_path.is_file():
            raise CommandError(f'Berkas CSV tidak ditemukan: {csv_path}')

        depok_kecs = list(
            Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID, batas_wilayah__isnull=False).order_by('id')
        )
        if len(depok_kecs) != 11:
            raise CommandError(
                f'Poligon PostGIS Kota Depok belum lengkap ({len(depok_kecs)}/11). '
                'Jalankan manage.py populate_kecamatan_geom --wilayah depok terlebih dahulu.'
            )

        raw_text = csv_path.read_text(encoding='utf-8-sig')
        lines = raw_text.splitlines()
        if not lines:
            raise CommandError('Berkas CSV kosong.')
        delim = ';' if lines[0].count(';') > lines[0].count(',') else ','
        rows = list(csv.DictReader(lines, delimiter=delim))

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
            bpjs = _to_bool(r.get('status_bpjs', 'Ya'))
            igd = _to_bool(r.get('igd_24_jam', 'Tidak'))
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
                    'sumber_referensi': sumber,
                    'lokasi_geometry': pt,
                }
            )

        if not cleaned:
            raise CommandError('Tidak ada baris Faskes valid untuk diimpor.')

        with transaction.atomic():
            Faskes.objects.all().delete()
            JenisFaskes.objects.all().delete()

            # Urutkan jenis faskes agar konsisten
            preferred_order = ['RS Umum', 'RS Khusus', 'Puskesmas', 'Klinik Pratama', 'Klinik Utama']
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
                    sumber_referensi=rec['sumber_referensi'],
                    lokasi_geometry=rec['lokasi_geometry'],
                )
                for rec in cleaned
            ]
            Faskes.objects.bulk_create(objs)

        kec_counts = Counter(r['kecamatan'].name for r in cleaned)
        jenis_counts = Counter(r['jenis'] for r in cleaned)
        self.stdout.write(self.style.SUCCESS(
            f'Berhasil mengimpor {len(jenis_map)} jenis faskes dan {len(objs)} Faskes Kota Depok ke PostGIS.'
        ))
        self.stdout.write(f'Komposisi jenis : {dict(jenis_counts)}')
        self.stdout.write(f'Sebaran wilayah : {dict(sorted(kec_counts.items()))}')
        if skipped:
            self.stdout.write(self.style.WARNING(f'Baris dilewati ({len(skipped)}): {skipped}'))
