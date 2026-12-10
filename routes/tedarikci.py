"""Tedarikçi CRUD: listele, detay (alım geçmişi), ekle, düzenle, sil."""
import psycopg2
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from db import calistir, hata_mesaji, sorgu
from dogrulama import Dogrulayici
from yetki import rol_gerekli

bp = Blueprint("tedarikci", __name__, url_prefix="/tedarikciler")


def _tedarikci_getir(tedarikci_id):
    t = sorgu("SELECT * FROM tedarikci WHERE tedarikci_id = %s", (tedarikci_id,), tek=True)
    if t is None:
        abort(404)
    return t


@bp.route("/")
@rol_gerekli("sahip", "personel")
def liste():
    tedarikciler = sorgu(
        """
        SELECT t.tedarikci_id, t.firma_adi, t.yetkili_kisi, t.telefon, t.email, t.aktif,
               COUNT(h.hareket_id)                           AS alim_sayisi,
               COALESCE(SUM(h.miktar * h.birim_maliyet), 0)  AS toplam_tutar,
               MAX(h.hareket_tarihi)                         AS son_alim
          FROM tedarikci t
          LEFT JOIN stok_hareketi h ON h.tedarikci_id = t.tedarikci_id
         GROUP BY t.tedarikci_id
         ORDER BY t.aktif DESC, t.firma_adi
        """
    )
    return render_template("tedarikci/liste.html", tedarikciler=tedarikciler)


@bp.route("/<int:tedarikci_id>")
@rol_gerekli("sahip", "personel")
def detay(tedarikci_id):
    tedarikci = _tedarikci_getir(tedarikci_id)
    alimlar = sorgu(
        """
        SELECT h.hareket_tarihi, u.urun_id, u.ad AS urun_adi, u.birim, h.miktar, h.birim_maliyet,
               h.miktar * h.birim_maliyet AS tutar, k.ad_soyad AS kaydeden
          FROM stok_hareketi h
          JOIN urun u           ON u.urun_id = h.urun_id
          LEFT JOIN kullanici k ON k.kullanici_id = h.kullanici_id
         WHERE h.tedarikci_id = %s
         ORDER BY h.hareket_tarihi DESC
        """,
        (tedarikci_id,),
    )
    return render_template("tedarikci/detay.html", tedarikci=tedarikci, alimlar=alimlar)


def _formu_oku():
    d = Dogrulayici(request.form)
    veri = {
        "firma_adi": d.metin("firma_adi", "Firma adı", en_fazla=120),
        "yetkili_kisi": d.metin("yetkili_kisi", "Yetkili kişi", zorunlu=False, en_fazla=100),
        "telefon": d.metin("telefon", "Telefon", zorunlu=False, en_fazla=20),
        "email": d.metin("email", "E-posta", zorunlu=False, en_fazla=120),
        "aktif": request.form.get("aktif") == "on",
    }
    if veri["email"] and "@" not in veri["email"]:
        d.hatalar.append("E-posta adresi geçerli görünmüyor.")
    return veri, d.hatalar


@bp.route("/ekle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def ekle():
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                calistir(
                    """
                    INSERT INTO tedarikci (firma_adi, yetkili_kisi, telefon, email, aktif)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (veri["firma_adi"], veri["yetkili_kisi"], veri["telefon"], veri["email"],
                     veri["aktif"]),
                )
                flash(f"“{veri['firma_adi']}” eklendi.", "basari")
                return redirect(url_for("tedarikci.liste"))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("tedarikci/form.html", tedarikci={**request.form, "aktif": veri["aktif"]},
                               baslik="Yeni tedarikçi")
    return render_template("tedarikci/form.html", tedarikci={"aktif": True}, baslik="Yeni tedarikçi")


@bp.route("/<int:tedarikci_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(tedarikci_id):
    tedarikci = _tedarikci_getir(tedarikci_id)
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                calistir(
                    """
                    UPDATE tedarikci
                       SET firma_adi = %s, yetkili_kisi = %s, telefon = %s, email = %s, aktif = %s
                     WHERE tedarikci_id = %s
                    """,
                    (veri["firma_adi"], veri["yetkili_kisi"], veri["telefon"], veri["email"],
                     veri["aktif"], tedarikci_id),
                )
                flash("Tedarikçi güncellendi.", "basari")
                return redirect(url_for("tedarikci.detay", tedarikci_id=tedarikci_id))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("tedarikci/form.html", tedarikci={**request.form, "aktif": veri["aktif"]},
                               baslik="Tedarikçiyi düzenle", tedarikci_id=tedarikci_id)
    return render_template("tedarikci/form.html", tedarikci=tedarikci,
                           baslik="Tedarikçiyi düzenle", tedarikci_id=tedarikci_id)


@bp.route("/<int:tedarikci_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(tedarikci_id):
    tedarikci = _tedarikci_getir(tedarikci_id)
    try:
        calistir("DELETE FROM tedarikci WHERE tedarikci_id = %s", (tedarikci_id,))
        flash(f"“{tedarikci['firma_adi']}” silindi.", "basari")
        return redirect(url_for("tedarikci.liste"))
    except psycopg2.Error as e:
        # Alım geçmişi olan tedarikçi silinemez; bunun yerine "pasif" yapılır
        flash(hata_mesaji(e, silme=True)
              + " Bu firmadan alım yapılmış. Silmek yerine düzenleyip “pasif” yapabilirsiniz.", "hata")
        return redirect(url_for("tedarikci.detay", tedarikci_id=tedarikci_id))
