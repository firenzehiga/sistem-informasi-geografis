from django.contrib.gis.db import models
from django.contrib.gis.geos import Point


class WilayahBase(models.Model):
    """Base abstrak untuk seluruh hierarki wilayah administratif Indonesia."""

    id = models.BigIntegerField(primary_key=True)
    name = models.CharField(max_length=255)
    alt_name = models.CharField(max_length=255, default='')
    latitude = models.FloatField(default=0)
    longitude = models.FloatField(default=0)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name


class Provinsi(WilayahBase):
    lokasi_geometry = models.PointField(srid=4326, blank=True, null=True)
    batas_wilayah = models.MultiPolygonField(srid=4326, blank=True, null=True)

    class Meta:
        db_table = 'provinces'
        verbose_name = 'Provinsi'
        verbose_name_plural = 'Daftar Provinsi'


class Kabkota(WilayahBase):
    province = models.ForeignKey(
        'Provinsi',
        on_delete=models.CASCADE,
        db_column='province_id',
        related_name='kabkota',
        db_constraint=True,
    )

    class Meta:
        db_table = 'regencies'
        verbose_name = 'Kabupaten/Kota'
        verbose_name_plural = 'Daftar Kabupaten/Kota'


class Kecamatan(WilayahBase):
    regency = models.ForeignKey(
        'Kabkota',
        on_delete=models.CASCADE,
        db_column='regency_id',
        related_name='kecamatan',
        db_constraint=True,
    )

    class Meta:
        db_table = 'districts'
        verbose_name = 'Kecamatan'
        verbose_name_plural = 'Daftar Kecamatan'


class KategoriUmkm(models.Model):
    """Kategori usaha mikro, kecil, dan menengah."""

    nama = models.CharField(max_length=45)

    class Meta:
        db_table = 'kategori_umkm'
        verbose_name = 'Kategori UMKM'
        verbose_name_plural = 'Daftar Kategori UMKM'

    def __str__(self):
        return self.nama


class Umkm(models.Model):
    """Entitas lokasi dan atribut UMKM yang terhubung ke Kecamatan & KategoriUmkm."""

    nama = models.CharField(max_length=100)
    latitude = models.FloatField(default=0)
    longitude = models.FloatField(default=0)
    rating = models.FloatField(default=0, blank=True, null=True)
    jml_review = models.IntegerField(default=0, blank=True, null=True)
    kecamatan = models.ForeignKey(
        'Kecamatan',
        on_delete=models.CASCADE,
        db_column='kecamatan_id',
        related_name='umkm',
        db_constraint=True,
    )
    kategori_umkm = models.ForeignKey(
        'KategoriUmkm',
        on_delete=models.CASCADE,
        db_column='kategori_umkm_id',
        related_name='umkm',
        db_constraint=True,
    )
    kategori_harga = models.IntegerField(default=0, blank=True, null=True)
    lokasi_jalan = models.IntegerField(default=0, blank=True, null=True)
    klaster = models.IntegerField(blank=True, null=True)
    label_klaster = models.CharField(max_length=100, default='', blank=True)
    lokasi_geometry = models.PointField(srid=4326, blank=True, null=True)

    class Meta:
        db_table = 'umkm'
        verbose_name = 'UMKM'
        verbose_name_plural = 'Daftar UMKM'

    def save(self, *args, **kwargs):
        # Isi titik PostGIS otomatis dari longitude/latitude bila lokasi_geometry belum diisi.
        if self.lokasi_geometry is None and self.latitude and self.longitude:
            self.lokasi_geometry = Point(self.longitude, self.latitude, srid=4326)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nama
