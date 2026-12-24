# Mapping 34 Ibu Kota Provinsi Indonesia sesuai nama provinsi di tabel `provinces` (Praktikum 12 & 13).

IBU_KOTA_PROVINSI = {
    'ACEH': 'Banda Aceh',
    'BALI': 'Denpasar',
    'BANTEN': 'Serang',
    'BENGKULU': 'Bengkulu',
    'DI YOGYAKARTA': 'Yogyakarta',
    'DKI JAKARTA': 'Jakarta',
    'GORONTALO': 'Gorontalo',
    'JAMBI': 'Jambi',
    'JAWA BARAT': 'Bandung',
    'JAWA TENGAH': 'Semarang',
    'JAWA TIMUR': 'Surabaya',
    'KALIMANTAN BARAT': 'Pontianak',
    'KALIMANTAN SELATAN': 'Banjarbaru',
    'KALIMANTAN TENGAH': 'Palangka Raya',
    'KALIMANTAN TIMUR': 'Samarinda',
    'KALIMANTAN UTARA': 'Tanjung Selor',
    'KEPULAUAN BANGKA BELITUNG': 'Pangkalpinang',
    'KEPULAUAN RIAU': 'Tanjungpinang',
    'LAMPUNG': 'Bandar Lampung',
    'MALUKU': 'Ambon',
    'MALUKU UTARA': 'Sofifi',
    'NUSA TENGGARA BARAT': 'Mataram',
    'NUSA TENGGARA TIMUR': 'Kupang',
    'PAPUA': 'Jayapura',
    'PAPUA BARAT': 'Manokwari',
    'RIAU': 'Pekanbaru',
    'SULAWESI BARAT': 'Mamuju',
    'SULAWESI SELATAN': 'Makassar',
    'SULAWESI TENGAH': 'Palu',
    'SULAWESI TENGGARA': 'Kendari',
    'SULAWESI UTARA': 'Manado',
    'SUMATERA BARAT': 'Padang',
    'SUMATERA SELATAN': 'Palembang',
    'SUMATERA UTARA': 'Medan',
}


def nama_ibu_kota(nama_provinsi: str | None) -> str:
    if not nama_provinsi:
        return 'BELUM TERSEDIA'
    ibu_kota = IBU_KOTA_PROVINSI.get(nama_provinsi.strip().upper())
    return ibu_kota.upper() if ibu_kota else 'BELUM TERSEDIA'
