"""Stok girişi (tedarikçiden mal kabulü) ve filtrelenebilir stok hareketleri (SQLAlchemy ORM)."""
from datetime import date, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import joinedload

from dogrulama import Dogrulayici
from hatalar import hata_mesaji
from models import StokHareketi, Tedarikci, Urun, db, kaydet
from yetki import rol_gerekli

bp = Blueprint("stok", __name__, url_prefix="/stok")


def _form_secenekleri():
    return {
        "urunler": db.session.scalars(select(Urun).order_by(Urun.ad)).all(),
        "tedarikciler": db.session.scalars(
            select(Tedarikci).where(Tedarikci.aktif).order_by(Tedarikci.firma_adi)).all(),
    }


@bp.route("/giris", methods=["GET", "POST"])
@rol_gerekli("sahip", "personel")
def giris():
    """Tedarikçiden mal geldi: stok_hareketi'ne 'giris' satırı yazılır.
    Ürünün stoğunu UYGULAMA değil, veritabanındaki trg_stok_guncelle trigger'ı artırır."""
    if request.method == "POST":
        d = Dogrulayici(request.form)
        hareket = StokHareketi(
            hareket_tipi="giris",
            urun_id=d.tam_sayi("urun_id", "Ürün"),
            tedarikci_id=d.tam_sayi("tedarikci_id", "Tedarikçi"),
            miktar=d.tam_sayi("miktar", "Miktar", en_az=1),
            birim_maliyet=d.ondalik("birim_maliyet", "Birim maliyet", en_az=0),
            aciklama=d.metin("aciklama", "Açıklama", zorunlu=False, en_fazla=250),
            kullanici_id=g.kullanici["id"],  # kaydeden: giriş yapmış personel (formdan alınmaz)
        )
        hatalar = d.hatalar
        if not hatalar:
            try:
                db.session.add(hareket)
                kaydet()
                urun = db.session.get(Urun, hareket.urun_id)  # trigger'ın güncellediği stok
                flash(f"Stok girişi kaydedildi: {urun.ad} yeni stok {urun.stok_miktari} {urun.birim}.",
                      "basari")
                return redirect(url_for("urun.detay", urun_id=urun.urun_id))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("stok/giris.html", form=request.form, **_form_secenekleri()), 400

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
@rol_gerekli("sahip", "personel")
def hareketler():
    """Personel, tedarikçi / ürün / tip / tarih aralığına göre filtreleyerek alım geçmişini görür."""
    f = {
        "tedarikci": request.args.get("tedarikci", type=int),
        "urun": request.args.get("urun", type=int),
        "tip": request.args.get("tip", ""),
        "baslangic": request.args.get("baslangic", ""),
        "bitis": request.args.get("bitis", ""),
    }
    h = StokHareketi
    sorgu = select(h).options(joinedload(h.urun), joinedload(h.tedarikci), joinedload(h.kaydeden))
    if f["tedarikci"]:
        sorgu = sorgu.where(h.tedarikci_id == f["tedarikci"])
    if f["urun"]:
        sorgu = sorgu.where(h.urun_id == f["urun"])
    if f["tip"] in ("giris", "cikis"):
        sorgu = sorgu.where(h.hareket_tipi == f["tip"])
    baslangic, bitis = _tarih(f["baslangic"]), _tarih(f["bitis"])
    if baslangic:
        sorgu = sorgu.where(h.hareket_tarihi >= baslangic)
    if bitis:
        sorgu = sorgu.where(h.hareket_tarihi < bitis + timedelta(days=1))  # bitiş günü de dahil

    satirlar = db.session.scalars(sorgu.order_by(h.hareket_tarihi.desc(), h.hareket_id.desc())).all()
    toplam_maliyet = sum(s.tutar for s in satirlar if s.tutar is not None)
    return render_template(
        "stok/hareketler.html", satirlar=satirlar, f=f, toplam_maliyet=toplam_maliyet,
        tedarikciler=db.session.scalars(select(Tedarikci).order_by(Tedarikci.firma_adi)).all(),
        urunler=db.session.scalars(select(Urun).order_by(Urun.ad)).all(),
    )
