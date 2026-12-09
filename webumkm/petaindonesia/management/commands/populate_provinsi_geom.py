import json
from pathlib import Path

from django.conf import settings
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon, Point, Polygon
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from petaindonesia.models import Provinsi


def _extract_multipolygon(geojson_path: Path) -> MultiPolygon:
    """Membaca FeatureCollection GeoJSON provinsi dan mengembalikannya sebagai MultiPolygon SRID 4326."""
    payload = json.loads(geojson_path.read_text(encoding='utf-8'))
    features = payload.get('features') or []
    if not features:
        raise CommandError(f'Tidak ada feature pada berkas {geojson_path.name}')

    geom_dict = features[0].get('geometry')
    if not geom_dict:
        raise CommandError(f'Geometry kosong pada berkas {geojson_path.name}')

    geom = GEOSGeometry(json.dumps(geom_dict), srid=4326)
    if isinstance(geom, Polygon):
        return MultiPolygon(geom, srid=4326)
    if not isinstance(geom, MultiPolygon):
        raise CommandError(f'Tipe geometri {geom.geom_type} tidak didukung di {geojson_path.name}')
    return geom


class Command(BaseCommand):
    help = 'Mengisi kolom PostGIS batas_wilayah (dan opsional lokasi_geometry) untuk model Provinsi.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--with-lokasi',
            action='store_true',
            help='Sekaligus mengisi lokasi_geometry dari longitude & latitude jika masih kosong.',
        )

    def handle(self, *args, **options):
        geojson_dir = Path(settings.BASE_DIR) / 'static' / 'json' / 'province'
        if not geojson_dir.is_dir():
            raise CommandError(f'Direktori GeoJSON tidak ditemukan: {geojson_dir}')

        geojson_files = sorted(geojson_dir.glob('*.geojson'))
        if not geojson_files:
            raise CommandError(f'Tidak ada berkas .geojson di {geojson_dir}')

        provinsi_map = {p.id: p for p in Provinsi.objects.all()}
        updated_batas = 0
        updated_lokasi = 0
        skipped = []

        with transaction.atomic():
            for path in geojson_files:
                if not path.stem.isdigit():
                    skipped.append(path.name)
                    continue

                prov = provinsi_map.get(int(path.stem))
                if prov is None:
                    skipped.append(path.name)
                    continue

                update_fields = ['batas_wilayah']
                prov.batas_wilayah = _extract_multipolygon(path)

                if options['with_lokasi'] and prov.lokasi_geometry is None:
                    if prov.longitude is not None and prov.latitude is not None:
                        prov.lokasi_geometry = Point(prov.longitude, prov.latitude, srid=4326)
                        update_fields.append('lokasi_geometry')
                        updated_lokasi += 1

                prov.save(update_fields=update_fields)
                updated_batas += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Berhasil memperbarui batas_wilayah untuk {updated_batas} provinsi'
                + (f' (dan {updated_lokasi} lokasi_geometry baru).' if options['with_lokasi'] else '.')
            )
        )
        if skipped:
            self.stdout.write(self.style.WARNING(f'Berkas dilewati: {", ".join(skipped)}'))
