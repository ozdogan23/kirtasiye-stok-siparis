"""Raporlar (işletme sahibi): kritik stok, aylık giriş-çıkış, tedarikçi özeti, en çok satanlar.
Hepsi JOIN + GROUP BY + aggregate (SUM, COUNT, MAX) sorgularıdır."""
from flask import Blueprint, render_template

from db import sorgu
from yetki import rol_gerekli

bp = Blueprint("rapor", __name__, url_prefix="/raporlar")


@bp.route("/")
@rol_gerekli("sahip")
def index():
    kritik = sorgu(
        """
        SELECT u.urun_id, u.urun_kodu, u.ad, k.ad AS kategori, u.birim,
               u.stok_miktari, u.kritik_seviye
          FROM urun u JOIN kategori k ON k.kategori_id = u.kategori_id
         WHERE u.stok_miktari < u.kritik_seviye
         ORDER BY u.stok_miktari
        """
    )
    aylik = sorgu(
        """
        SELECT TO_CHAR(DATE_TRUNC('month', hareket_tarihi), 'YYYY-MM')        AS ay,
               COALESCE(SUM(miktar) FILTER (WHERE hareket_tipi = 'giris'), 0) AS giris,
               COALESCE(SUM(miktar) FILTER (WHERE hareket_tipi = 'cikis'), 0) AS cikis
          FROM stok_hareketi
         GROUP BY 1
         ORDER BY 1
        """
    )
    tedarikci = sorgu(
        """
        SELECT t.tedarikci_id, t.firma_adi,
               COUNT(*)                        AS alim_sayisi,
               SUM(h.miktar)                   AS toplam_adet,
               SUM(h.miktar * h.birim_maliyet) AS toplam_maliyet,
               MAX(h.hareket_tarihi)           AS son_alim
          FROM stok_hareketi h JOIN tedarikci t ON t.tedarikci_id = h.tedarikci_id
         WHERE h.hareket_tipi = 'giris'
         GROUP BY t.tedarikci_id, t.firma_adi
         ORDER BY toplam_maliyet DESC
        """
    )
    en_cok_satan = sorgu(
        """
        SELECT u.urun_id, u.ad, u.birim,
               SUM(sk.miktar)                  AS satilan,
               SUM(sk.miktar * sk.birim_fiyat) AS ciro
          FROM siparis_kalemi sk
          JOIN siparis s ON s.siparis_id = sk.siparis_id
          JOIN urun u    ON u.urun_id = sk.urun_id
         WHERE s.durum IN ('onaylandi', 'teslim_edildi')
         GROUP BY u.urun_id, u.ad, u.birim
         ORDER BY ciro DESC
         LIMIT 5
        """
    )
    # Grafik verisi Python listesine çevrilir; şablonda |tojson ile JavaScript'e aktarılır
    grafik = {
        "aylar": [s["ay"] for s in aylik],
        "giris": [int(s["giris"]) for s in aylik],
        "cikis": [int(s["cikis"]) for s in aylik],
    }
    return render_template("rapor/index.html", kritik=kritik, aylik=aylik, tedarikci=tedarikci,
                           en_cok_satan=en_cok_satan, grafik=grafik)
