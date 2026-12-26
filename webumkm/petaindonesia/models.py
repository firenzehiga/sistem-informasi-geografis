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
    lokasi_geometry = models.PointField(srid=4326, blank=True, null=True)
    batas_wilayah = models.MultiPolygonField(srid=4326, blank=True, null=True)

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


class JenisFaskes(models.Model):
    """Master jenis fasilitas kesehatan (RS Umum, RS Khusus, Puskesmas, Klinik)."""

    nama = models.CharField(max_length=50, unique=True)

    class Meta:
        db_table = 'jenis_faskes'
        verbose_name = 'Jenis Faskes'
        verbose_name_plural = 'Daftar Jenis Faskes'

    def __str__(self):
        return self.nama


class Faskes(models.Model):
    """Entitas Fasilitas Kesehatan Kota Depok yang terhubung ke Kecamatan & JenisFaskes."""

    nama = models.CharField(max_length=120)
    jenis_faskes = models.ForeignKey(
        'JenisFaskes',
        on_delete=models.CASCADE,
        db_column='jenis_faskes_id',
        related_name='faskes',
        db_constraint=True,
    )
    kecamatan = models.ForeignKey(
        'Kecamatan',
        on_delete=models.CASCADE,
        db_column='kecamatan_id',
        related_name='faskes',
        db_constraint=True,
    )
    kelas_faskes = models.CharField(max_length=20, default='FKTP')
    status_kepemilikan = models.CharField(max_length=30, default='Pemerintah')
    alamat = models.TextField(default='', blank=True)
    latitude = models.FloatField(default=0)
    longitude = models.FloatField(default=0)
    status_bpjs = models.BooleanField(default=True, blank=True, null=True)
    igd_24_jam = models.BooleanField(default=False)
    rating = models.FloatField(default=None, blank=True, null=True)
    jml_review = models.IntegerField(default=0, blank=True, null=True)
    akses_jalan = models.CharField(max_length=30, default='', blank=True)
    kelas_jalan_osm = models.CharField(max_length=120, default='', blank=True)
    sumber_referensi = models.CharField(max_length=200, default='', blank=True)
    lokasi_geometry = models.PointField(srid=4326, blank=True, null=True)

    class Meta:
        db_table = 'faskes'
        verbose_name = 'Fasilitas Kesehatan'
        verbose_name_plural = 'Daftar Fasilitas Kesehatan'

    def save(self, *args, **kwargs):
        if self.latitude and self.longitude:
            self.lokasi_geometry = Point(self.longitude, self.latitude, srid=4326)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nama
