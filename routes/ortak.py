"""Birden fazla sayfanın kullandığı ortak sorgular."""
from db import sorgu


def personel_listesi():
    """İşlem yapabilecek kullanıcılar (sahip + personel).
    Aşama 4'te giriş yapan kullanıcı otomatik alınacak; şimdilik formdan seçiliyor."""
    return sorgu(
        "SELECT kullanici_id, ad_soyad, rol FROM kullanici "
        "WHERE rol IN ('sahip', 'personel') ORDER BY rol DESC, ad_soyad"
    )


def personel_mi(kullanici_id):
    """Seçilen kullanıcı gerçekten sahip/personel mi? (Formdaki değere güvenilmez.)"""
    satir = sorgu(
        "SELECT 1 FROM kullanici WHERE kullanici_id = %s AND rol IN ('sahip', 'personel')",
        (kullanici_id,), tek=True,
    )
    return satir is not None
