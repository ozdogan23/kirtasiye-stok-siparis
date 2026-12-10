"""Stok girişi (tedarikçiden mal kabulü) ve filtrelenebilir stok hareketleri."""
from datetime import date

import psycopg2
from flask import Blueprint, flash, redirect, render_template, request, url_for

from db import calistir, hata_mesaji, sorgu
from dogrulama import Dogrulayici
from routes.ortak import personel_listesi, personel_mi

bp = Blueprint("stok", __name__, url_prefix="/stok")


def _form_secenekleri():
    return {
        "urunler": sorgu("SELECT urun_id, urun_kodu, ad, birim, stok_miktari FROM urun ORDER BY ad"),
        "tedarikciler": sorgu("SELECT tedarikci_id, firma_adi FROM tedarikci WHERE aktif ORDER BY firma_adi"),
        "personeller": personel_listesi(),
    }


@bp.route("/giris", methods=["GET", "POST"])
def giris():
    """Tedarikçiden mal geldi: stok_hareketi'ne 'giris' satırı yazılır.
    Ürünün stoğunu UYGULAMA değil, veritabanındaki trg_stok_guncelle trigger'ı artırır."""
    if request.method == "POST":
        d = Dogrulayici(request.form)
        urun_id = d.tam_sayi("urun_id", "Ürün")
        tedarikci_id = d.tam_sayi("tedarikci_id", "Tedarikçi")
        miktar = d.tam_sayi("miktar", "Miktar", en_az=1)
        birim_maliyet = d.ondalik("birim_maliyet", "Birim maliyet", en_az=0)
        kullanici_id = d.tam_sayi("kullanici_id", "Kaydeden personel")
        aciklama = d.metin("aciklama", "Açıklama", zorunlu=False, en_fazla=250)
        hatalar = d.hatalar
        if kullanici_id and not personel_mi(kullanici_id):
            hatalar.append("Stok girişini yalnızca personel veya işletme sahibi yapabilir.")

        if not hatalar:
            try:
                calistir(
                    """
                    INSERT INTO stok_hareketi
                           (urun_id, hareket_tipi, miktar, birim_maliyet, tedarikci_id, kullanici_id, aciklama)
                    VALUES (%s, 'giris', %s, %s, %s, %s, %s)
                    """,
                    (urun_id, miktar, birim_maliyet, tedarikci_id, kullanici_id, aciklama),
                )
                urun = sorgu("SELECT ad, stok_miktari, birim FROM urun WHERE urun_id = %s",
                             (urun_id,), tek=True)
                flash(f"Stok girişi kaydedildi: {urun['ad']} yeni stok {urun['stok_miktari']} {urun['birim']}.",
                      "basari")
                return redirect(url_for("urun.detay", urun_id=urun_id))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("stok/giris.html", form=request.form, **_form_secenekleri())

    # GET: ürün sayfasından gelindiyse o ürün seçili gelsin (?urun=7)
    return render_template("stok/giris.html", form={"urun_id": request.args.get("urun", "")},
                           **_form_secenekleri())


def _tarih(metin):
    """'2026-10-01' -> date; boş veya hatalıysa None."""
    try:
        return date.fromisoformat(metin) if metin else None
    except ValueError:
        flash("Tarih biçimi geçersiz, filtre uygulanmadı.", "hata")
        return None


@bp.route("/hareketler")
def hareketler():
    """Personel, tedarikçi / ürün / tip / tarih aralığına göre filtreleyerek alım geçmişini görür."""
    f = {
        "tedarikci": request.args.get("tedarikci", type=int),
        "urun": request.args.get("urun", type=int),
        "tip": request.args.get("tip", ""),
        "baslangic": request.args.get("baslangic", ""),
        "bitis": request.args.get("bitis", ""),
    }
    kosullar, params = [], []
    if f["tedarikci"]:
        kosullar.append("h.tedarikci_id = %s")
        params.append(f["tedarikci"])
    if f["urun"]:
        kosullar.append("h.urun_id = %s")
        params.append(f["urun"])
    if f["tip"] in ("giris", "cikis"):
        kosullar.append("h.hareket_tipi = %s")
        params.append(f["tip"])
    baslangic, bitis = _tarih(f["baslangic"]), _tarih(f["bitis"])
    if baslangic:
        kosullar.append("h.hareket_tarihi >= %s")
        params.append(baslangic)
    if bitis:
        kosullar.append("h.hareket_tarihi < %s::date + 1")  # bitiş günü de dahil
        params.append(bitis)
    where = ("WHERE " + " AND ".join(kosullar)) if kosullar else ""

    satirlar = sorgu(
        f"""
        SELECT h.hareket_id, h.hareket_tarihi, h.hareket_tipi, h.miktar, h.birim_maliyet,
               h.siparis_id, u.urun_id, u.ad AS urun_adi, u.birim,
               t.tedarikci_id, t.firma_adi, k.ad_soyad AS kaydeden
          FROM stok_hareketi h
          JOIN urun u           ON u.urun_id = h.urun_id
          LEFT JOIN tedarikci t ON t.tedarikci_id = h.tedarikci_id
          LEFT JOIN kullanici k ON k.kullanici_id = h.kullanici_id
          {where}
         ORDER BY h.hareket_tarihi DESC, h.hareket_id DESC
        """,
        params,
    )
    toplam_maliyet = sum((s["miktar"] * s["birim_maliyet"]) for s in satirlar if s["birim_maliyet"] is not None)
    return render_template(
        "stok/hareketler.html", satirlar=satirlar, f=f, toplam_maliyet=toplam_maliyet,
        tedarikciler=sorgu("SELECT tedarikci_id, firma_adi FROM tedarikci ORDER BY firma_adi"),
        urunler=sorgu("SELECT urun_id, ad FROM urun ORDER BY ad"),
    )
