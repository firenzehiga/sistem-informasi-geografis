from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin
from .models import Provinsi, Kabkota, Kecamatan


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
class KecamatanAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'regency', 'alt_name', 'latitude', 'longitude')
    search_fields = ('id', 'name', 'alt_name', 'regency__name')
    autocomplete_fields = ('regency',)
    ordering = ('id',)
