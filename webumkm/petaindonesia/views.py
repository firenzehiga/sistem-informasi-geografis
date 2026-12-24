from django.http import HttpResponse
from django.shortcuts import render

from .models import Kabkota, Kecamatan, Provinsi, Umkm

DEPOK_REGENCY_ID = 3276


def landing(request):
    stats = {
        'total_provinsi': Provinsi.objects.count(),
        'total_provinsi_geom': Provinsi.objects.filter(batas_wilayah__isnull=False).count(),
        'total_kabkota': Kabkota.objects.count(),
        'total_kecamatan': Kecamatan.objects.count(),
        'total_kecamatan_depok': Kecamatan.objects.filter(regency_id=DEPOK_REGENCY_ID).count(),
        'total_kecamatan_depok_geom': Kecamatan.objects.filter(
            regency_id=DEPOK_REGENCY_ID,
            batas_wilayah__isnull=False,
        ).count(),
        'total_umkm': Umkm.objects.count(),
    }
    return render(request, 'petaindonesia/landing.html', {'stats': stats})


def welcome(request):
    return HttpResponse("<h1>Selamat Datang di Situs Kami !</h1>")
