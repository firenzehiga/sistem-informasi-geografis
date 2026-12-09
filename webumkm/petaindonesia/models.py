from django.contrib.gis.db import models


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
