"""Müşteri listesi ve müşteri detayı (siparişleri).
Müşteri kaydı Aşama 4'te “Kayıt ol” ekranıyla yapılacak (şifre hashleme ile)."""
from flask import Blueprint, abort, render_template

from db import sorgu
from yetki import rol_gerekli

bp = Blueprint("musteri", __name__, url_prefix="/musteriler")


@bp.route("/")
@rol_gerekli("sahip", "personel")
def liste():
    # Harcama yalnızca onaylanan/teslim edilen siparişlerden hesaplanır
    musteriler = sorgu(
        """
        SELECT m.musteri_id, k.ad_soyad, k.email, m.telefon, m.firma_adi,
               COUNT(DISTINCT s.siparis_id) AS siparis_sayisi,
               COALESCE(SUM(sk.miktar * sk.birim_fiyat)
                        FILTER (WHERE s.durum IN ('onaylandi', 'teslim_edildi')), 0) AS harcama
          FROM musteri m
          JOIN kullanici k            ON k.kullanici_id = m.musteri_id
          LEFT JOIN siparis s         ON s.musteri_id = m.musteri_id
          LEFT JOIN siparis_kalemi sk ON sk.siparis_id = s.siparis_id
         GROUP BY m.musteri_id, k.ad_soyad, k.email, m.telefon, m.firma_adi
         ORDER BY harcama DESC
        """
    )
    return render_template("musteri/liste.html", musteriler=musteriler)


@bp.route("/<int:musteri_id>")
@rol_gerekli("sahip", "personel")
def detay(musteri_id):
    musteri = sorgu(
        """SELECT m.*, k.ad_soyad, k.email, k.kayit_tarihi
             FROM musteri m JOIN kullanici k ON k.kullanici_id = m.musteri_id
            WHERE m.musteri_id = %s""",
        (musteri_id,), tek=True,
    )
    if musteri is None:
        abort(404)
    siparisler = sorgu(
        """
        SELECT s.siparis_id, s.siparis_tarihi, s.durum,
               COALESCE(SUM(sk.miktar * sk.birim_fiyat), 0) AS toplam
          FROM siparis s
          LEFT JOIN siparis_kalemi sk ON sk.siparis_id = s.siparis_id
         WHERE s.musteri_id = %s
         GROUP BY s.siparis_id
         ORDER BY s.siparis_tarihi DESC
        """,
        (musteri_id,),
    )
    return render_template("musteri/detay.html", musteri=musteri, siparisler=siparisler)
