import json
from collections import defaultdict
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.contrib.gis.geos import GEOSGeometry, MultiPolygon, Point, Polygon
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from petaindonesia.models import Kecamatan

WILAYAH_SOURCES = {
    'depok': (
        'https://raw.githubusercontent.com/JfrAziz/indonesia-district/master/'
        'id32_jawa_barat/id3276_kota_depok/id3276_kota_depok.geojson'
    ),
    'kota_bogor': (
        'https://raw.githubusercontent.com/JfrAziz/indonesia-district/master/'
        'id32_jawa_barat/id3271_kota_bogor/id3271_kota_bogor.geojson'
    ),
    'kab_bogor': (
        'https://raw.githubusercontent.com/JfrAziz/indonesia-district/master/'
        'id32_jawa_barat/id3201_bogor/id3201_bogor.geojson'
    ),
}


def _load_geojson(wilayah: str, local_file: str | None) -> dict:
    if local_file:
        path = Path(local_file)
        if not path.is_file():
            raise CommandError(f'Berkas GeoJSON lokal tidak ditemukan: {path}')
        return json.loads(path.read_text(encoding='utf-8'))

    url = WILAYAH_SOURCES[wilayah]
    req = Request(url, headers={'User-Agent': 'WebGIS-Depok-Django/1.0'})
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except URLError as exc:
        raise CommandError(f'Gagal mengunduh GeoJSON dari {url}: {exc}') from exc


def _parse_district_id(raw_code: object) -> int | None:
    if raw_code is None:
        return None
    cleaned = str(raw_code).strip().lower()
    if cleaned.startswith('id'):
        cleaned = cleaned[2:]
    return int(cleaned) if cleaned.isdigit() else None


def _dissolve_to_multipolygon(geoms: list[GEOSGeometry]) -> MultiPolygon:
    merged = geoms[0]
    for geom in geoms[1:]:
        merged = merged.union(geom)

    if not merged.valid:
        merged = merged.buffer(0)

    merged.srid = 4326
    if isinstance(merged, Polygon):
        return MultiPolygon(merged, srid=4326)
    if isinstance(merged, MultiPolygon):
        return merged
    raise CommandError(f'Hasil union menghasilkan tipe geometri tidak didukung: {merged.geom_type}')


class Command(BaseCommand):
    help = (
        'Mengisi kolom PostGIS batas_wilayah dan lokasi_geometry untuk model Kecamatan '
        'dengan menggabungkan (dissolve) poligon kelurahan dari JfrAziz/indonesia-district.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--wilayah',
            choices=sorted(WILAYAH_SOURCES.keys()),
            default='depok',
            help='Preset wilayah kabupaten/kota yang akan diisi (default: depok).',
        )
        parser.add_argument(
            '--local-file',
            dest='local_file',
            default=None,
            help='Opsional: path ke berkas GeoJSON lokal alih-alih mengunduh dari GitHub.',
        )

    def handle(self, *args, **options):
        wilayah = options['wilayah']
        payload = _load_geojson(wilayah, options['local_file'])
        features = payload.get('features') or []
        if not features:
            raise CommandError('Berkas GeoJSON tidak memiliki feature.')

        grouped: dict[int, list[GEOSGeometry]] = defaultdict(list)
        for feature in features:
            props = feature.get('properties') or {}
            geom_dict = feature.get('geometry')
            district_id = _parse_district_id(props.get('district_code'))
            if district_id is None or not geom_dict:
                continue
            geom = GEOSGeometry(json.dumps(geom_dict), srid=4326)
            if not geom.valid:
                geom = geom.buffer(0)
                geom.srid = 4326
            grouped[district_id].append(geom)

        if not grouped:
            raise CommandError('Tidak ditemukan feature dengan properti district_code yang valid.')

        kecamatan_map = Kecamatan.objects.in_bulk(grouped.keys())
        updated = 0
        missing_ids = []

        with transaction.atomic():
            corrected_coords = []
            for district_id, geoms in sorted(grouped.items()):
                kec = kecamatan_map.get(district_id)
                if kec is None:
                    missing_ids.append(str(district_id))
                    continue

                kec.batas_wilayah = _dissolve_to_multipolygon(geoms)
                update_fields = ['batas_wilayah', 'lokasi_geometry']

                raw_point = (
                    Point(kec.longitude, kec.latitude, srid=4326)
                    if kec.longitude is not None and kec.latitude is not None
                    else None
                )
                if raw_point is not None and kec.batas_wilayah.contains(raw_point):
                    kec.lokasi_geometry = raw_point
                else:
                    surface_pt = kec.batas_wilayah.point_on_surface
                    surface_pt.srid = 4326
                    kec.lokasi_geometry = surface_pt
                    kec.latitude = round(surface_pt.y, 5)
                    kec.longitude = round(surface_pt.x, 5)
                    update_fields.extend(['latitude', 'longitude'])
                    corrected_coords.append(f'{kec.id} {kec.name}')

                kec.save(update_fields=update_fields)
                updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Berhasil memperbarui batas_wilayah & lokasi_geometry untuk {updated} kecamatan ({wilayah}).'
            )
        )
        if corrected_coords:
            self.stdout.write(
                self.style.WARNING(
                    f'Koordinat dikoreksi ke dalam poligon (point_on_surface): {", ".join(corrected_coords)}'
                )
            )
        if missing_ids:
            self.stdout.write(
                self.style.WARNING(f'ID kecamatan tidak ditemukan di database: {", ".join(missing_ids)}')
            )
