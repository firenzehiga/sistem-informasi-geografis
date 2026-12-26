from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin
from .models import Provinsi, Kabkota, Kecamatan, KategoriUmkm, Umkm, JenisFaskes, Faskes


@admin.register(Provinsi)
class ProvinsiAdmin(GISModelAdmin):
    list_display = ('id', 'name', 'alt_name', 'latitude', 'longitude')
    search_fields = ('id', 'name', 'alt_name')
    ordering = ('id',)


@admin.register(Kabkota)
class KabkotaAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'province', 'alt_name', 'latitude', 'longitude')
    search_fields = ('id', 'name', 'alt_name', 'province__name')
    list_filter = ('province',)
    ordering = ('id',)


@admin.register(Kecamatan)
class KecamatanAdmin(GISModelAdmin):
    list_display = ('id', 'name', 'regency', 'alt_name', 'latitude', 'longitude')
    search_fields = ('id', 'name', 'alt_name', 'regency__name')
    autocomplete_fields = ('regency',)
    ordering = ('id',)


@admin.register(KategoriUmkm)
class KategoriUmkmAdmin(admin.ModelAdmin):
    list_display = ('id', 'nama')
    search_fields = ('id', 'nama')
    ordering = ('id',)


@admin.register(Umkm)
class UmkmAdmin(GISModelAdmin):
    list_display = (
        'id',
        'nama',
        'kategori_umkm',
        'kecamatan',
        'rating',
        'jml_review',
        'klaster',
        'label_klaster',
    )
    search_fields = ('id', 'nama', 'kecamatan__name', 'kategori_umkm__nama', 'label_klaster')
    list_filter = ('kategori_umkm', 'klaster')
    autocomplete_fields = ('kecamatan',)
    ordering = ('id',)


@admin.register(JenisFaskes)
class JenisFaskesAdmin(admin.ModelAdmin):
    list_display = ('id', 'nama')
    search_fields = ('id', 'nama')
    ordering = ('id',)


@admin.register(Faskes)
class FaskesAdmin(GISModelAdmin):
    list_display = (
        'id',
        'nama',
        'jenis_faskes',
        'kelas_faskes',
        'kecamatan',
        'rating',
        'jml_review',
        'akses_jalan',
        'status_kepemilikan',
        'status_bpjs',
        'igd_24_jam',
    )
    search_fields = ('id', 'nama', 'alamat', 'kecamatan__name', 'jenis_faskes__nama')
    list_filter = ('jenis_faskes', 'kelas_faskes', 'akses_jalan', 'status_kepemilikan', 'status_bpjs', 'igd_24_jam')
    autocomplete_fields = ('kecamatan',)
    ordering = ('id',)
