from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.overview, name='overview'),
    path('faskes/', views.faskes, name='faskes'),
    path('wilayah/', views.wilayah, name='wilayah'),
    path('rute/', views.rute, name='rute'),
    # API JSON terpadu (UMKM Depok + Faskes Depok + CRUD + Praktikum 13 + PostGIS GeoJSON)
    path('api/umkm-analisis/', views.api_umkm_analisis, name='api_umkm_analisis'),
    path('api/umkm/create/', views.api_umkm_create, name='api_umkm_create'),
    path('api/umkm/<int:umkm_id>/update/', views.api_umkm_update, name='api_umkm_update'),
    path('api/umkm/<int:umkm_id>/delete/', views.api_umkm_delete, name='api_umkm_delete'),
    path('api/faskes-analisis/', views.api_faskes_analisis, name='api_faskes_analisis'),
    path('api/faskes/create/', views.api_faskes_create, name='api_faskes_create'),
    path('api/faskes/<int:faskes_id>/update/', views.api_faskes_update, name='api_faskes_update'),
    path('api/faskes/<int:faskes_id>/delete/', views.api_faskes_delete, name='api_faskes_delete'),
    path('api/detect-kecamatan/', views.api_detect_kecamatan, name='api_detect_kecamatan'),
    path('api/geocode/', views.api_geocode, name='api_geocode'),
    path('api/depok-kecamatan.geojson', views.depok_kecamatan_geojson, name='depok_kecamatan_geojson'),
    path('api/analisis/', views.api_analisis, name='api_analisis'),
    path('api/kabkota/', views.api_kabkota, name='api_kabkota'),
    # Redirect kompatibilitas dari rute lama
    path('jangkauan/', views.legacy_jangkauan_redirect, name='jangkauan'),
    path('klaster/', views.legacy_klaster_redirect, name='klaster'),
    path('umkm/', views.legacy_umkm_redirect, name='umkm'),
]
