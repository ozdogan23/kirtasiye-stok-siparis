"""Sipariş akışı: listele, detay, yeni sipariş, onayla, iptal, teslim, sil.

Durum makinesi veritabanındaki trg_durum_gecisi trigger'ı ile korunur:
    beklemede -> onaylandi | reddedildi | iptal
    onaylandi -> teslim_edildi
Onay işlemi veritabanındaki siparis_onayla() fonksiyonunu çağırır:
stok yeterliyse stok düşer, bir kalem bile yetmezse sipariş reddedilir.

Yetkiler:
    müşteri  -> yalnızca KENDİ siparişlerini görür, sipariş verir, bekleyen siparişini iptal eder
    personel -> tüm siparişleri görür, onaylar, teslim eder, telefonla gelen siparişi girer
    sahip    -> personelin yaptıkları + sipariş silme
"""
import psycopg2
import psycopg2.extras
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import calistir, get_db, hata_mesaji, sorgu
from yetki import giris_gerekli, rol, rol_gerekli

bp = Blueprint("siparis", __name__, url_prefix="/siparisler")

BOS_SATIR_SAYISI = 5  # yeni sipariş formundaki ürün satırı sayısı


def _siparis_getir(siparis_id):
    siparis = sorgu(
        """
        SELECT s.*, k.ad_soyad AS musteri_adi, k.email AS musteri_email,
               m.telefon, m.adres, m.firma_adi, p.ad_soyad AS personel_adi
          FROM siparis s
          JOIN musteri m        ON m.musteri_id = s.musteri_id
          JOIN kullanici k      ON k.kullanici_id = m.musteri_id
          LEFT JOIN kullanici p ON p.kullanici_id = s.isleyen_personel_id
         WHERE s.siparis_id = %s
        """,
        (siparis_id,), tek=True,
    )
    # Müşteri başkasının siparişini açmaya çalışırsa "yok" deriz (403 bile demeyiz:
    # böylece hangi sipariş numaralarının var olduğu da anlaşılmaz)
    if siparis is None or (rol("musteri") and siparis["musteri_id"] != g.kullanici["id"]):
        abort(404)
    return siparis


@bp.route("/")
@giris_gerekli
def liste():
    durum = request.args.get("durum", "")
    kosullar, params = [], []
    if rol("musteri"):
        kosullar.append("s.musteri_id = %s")
        params.append(g.kullanici["id"])
    if durum in DURUMLAR:
        kosullar.append("s.durum = %s")
        params.append(durum)
    where = ("WHERE " + " AND ".join(kosullar)) if kosullar else ""

    # JOIN + GROUP BY + SUM: toplam tutar saklanmaz, her seferinde hesaplanır
    siparisler = sorgu(
        f"""
        SELECT s.siparis_id, s.siparis_tarihi, s.durum, k.ad_soyad AS musteri,
               COUNT(sk.urun_id)                           AS kalem_sayisi,
               COALESCE(SUM(sk.miktar * sk.birim_fiyat), 0) AS toplam
          FROM siparis s
          JOIN kullanici k            ON k.kullanici_id = s.musteri_id
          LEFT JOIN siparis_kalemi sk ON sk.siparis_id = s.siparis_id
          {where}
         GROUP BY s.siparis_id, s.siparis_tarihi, s.durum, k.ad_soyad
         ORDER BY s.siparis_id DESC
        """,
        params,
    )
    sayi_kosulu, sayi_param = ("WHERE musteri_id = %s", [g.kullanici["id"]]) if rol("musteri") else ("", [])
    sayilar = {s["durum"]: s["adet"] for s in sorgu(
        f"SELECT durum, COUNT(*) AS adet FROM siparis {sayi_kosulu} GROUP BY durum", sayi_param)}
    return render_template("siparis/liste.html", siparisler=siparisler, secili_durum=durum,
                           sayilar=sayilar)


DURUMLAR = ("beklemede", "onaylandi", "reddedildi", "iptal", "teslim_edildi")


@bp.route("/<int:siparis_id>")
@giris_gerekli
def detay(siparis_id):
    siparis = _siparis_getir(siparis_id)
    kalemler = sorgu(
        """
        SELECT sk.urun_id, u.urun_kodu, u.ad, u.birim, sk.miktar, sk.birim_fiyat,
               sk.miktar * sk.birim_fiyat AS tutar,
               u.stok_miktari, u.satis_fiyati AS guncel_fiyat
          FROM siparis_kalemi sk
          JOIN urun u ON u.urun_id = sk.urun_id
         WHERE sk.siparis_id = %s
         ORDER BY u.ad
        """,
        (siparis_id,),
    )
    toplam = sum(k["tutar"] for k in kalemler)
    return render_template("siparis/detay.html", siparis=siparis, kalemler=kalemler, toplam=toplam)


# ---------------------------------------------------------------------------
# Yeni sipariş
# ---------------------------------------------------------------------------
def _yeni_form_secenekleri():
    secenekler = {
        "urunler": sorgu("SELECT urun_id, ad, birim, satis_fiyati, stok_miktari FROM urun ORDER BY ad"),
        "musteriler": [],
    }
    if not rol("musteri"):
        # Personel telefonla gelen siparişi müşteri adına girer
        secenekler["musteriler"] = sorgu(
            """
            SELECT m.musteri_id, k.ad_soyad, m.firma_adi
              FROM musteri m JOIN kullanici k ON k.kullanici_id = m.musteri_id
             WHERE k.rol = 'musteri'
             ORDER BY k.ad_soyad
            """
        )
    return secenekler


def _kalemleri_oku():
    """Formdaki ürün satırlarını okur. Boş satırları atlar, aynı ürün iki kez
    seçildiyse miktarlarını birleştirir (PK siparis_id + urun_id tekrar edemez)."""
    urun_idler = request.form.getlist("urun_id")
    miktarlar = request.form.getlist("miktar")
    kalemler, hatalar = {}, []
    for sira, (u, m) in enumerate(zip(urun_idler, miktarlar), start=1):
        u, m = u.strip(), m.strip()
        if not u and not m:
            continue
        if not u or not m:
            hatalar.append(f"{sira}. satırda hem ürün hem miktar seçilmeli.")
            continue
        try:
            urun_id, miktar = int(u), int(m)
        except ValueError:
            hatalar.append(f"{sira}. satırdaki değerler geçersiz.")
            continue
        if miktar < 1:
            hatalar.append(f"{sira}. satırda miktar en az 1 olmalı.")
            continue
        kalemler[urun_id] = kalemler.get(urun_id, 0) + miktar
    if not kalemler and not hatalar:
        hatalar.append("Siparişe en az bir ürün eklenmeli.")
    return kalemler, hatalar


def _musteri_mi(musteri_id):
    satir = sorgu(
        """SELECT 1 FROM musteri m JOIN kullanici k ON k.kullanici_id = m.musteri_id
            WHERE m.musteri_id = %s AND k.rol = 'musteri'""",
        (musteri_id,), tek=True,
    )
    return satir is not None


@bp.route("/yeni", methods=["GET", "POST"])
@giris_gerekli
def yeni():
    if request.method == "POST":
        hatalar = []
        if rol("musteri"):
            musteri_id = g.kullanici["id"]  # müşteri yalnızca kendi adına sipariş verebilir
        else:
            try:
                musteri_id = int(request.form.get("musteri_id", ""))
            except ValueError:
                musteri_id = None
                hatalar.append("Müşteri seçilmeli.")
        if musteri_id and not _musteri_mi(musteri_id):
            hatalar.append("Seçilen kişi müşteri değil.")
        kalemler, kalem_hatalari = _kalemleri_oku()
        hatalar += kalem_hatalari

        if not hatalar:
            # TRANSACTION: sipariş + tüm kalemleri ya hep birlikte kaydedilir ya hiçbiri
            db = get_db()
            try:
                with db.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute("INSERT INTO siparis (musteri_id) VALUES (%s) RETURNING siparis_id",
                                (musteri_id,))
                    siparis_id = cur.fetchone()["siparis_id"]
                    for urun_id, miktar in kalemler.items():
                        # Birim fiyat formdan değil, ürünün o anki fiyatından alınır
                        cur.execute(
                            """
                            INSERT INTO siparis_kalemi (siparis_id, urun_id, miktar, birim_fiyat)
                            SELECT %s, urun_id, %s, satis_fiyati FROM urun WHERE urun_id = %s
                            """,
                            (siparis_id, miktar, urun_id),
                        )
                        if cur.rowcount == 0:
                            raise ValueError("Seçilen ürünlerden biri bulunamadı.")
                db.commit()
                flash(f"Sipariş #{siparis_id} oluşturuldu, durumu “beklemede”.", "basari")
                return redirect(url_for("siparis.detay", siparis_id=siparis_id))
            except ValueError as e:
                db.rollback()
                hatalar.append(str(e))
            except psycopg2.Error as e:
                db.rollback()
                hatalar.append(hata_mesaji(e))

        for h in hatalar:
            flash(h, "hata")
        satirlar = list(zip(request.form.getlist("urun_id"), request.form.getlist("miktar")))
        return render_template("siparis/yeni.html", secili_musteri=request.form.get("musteri_id", ""),
                               satirlar=satirlar, **_yeni_form_secenekleri()), 400

    satirlar = [("", "")] * BOS_SATIR_SAYISI
    # Ürün sayfasından "Sipariş ver" ile gelindiyse ilk satırda o ürün seçili olsun
    if request.args.get("urun"):
        satirlar = [(request.args["urun"], "1")] + satirlar[1:]
    return render_template("siparis/yeni.html", secili_musteri="", satirlar=satirlar,
                           **_yeni_form_secenekleri())


# ---------------------------------------------------------------------------
# Durum değiştiren işlemler (hepsi POST)
# ---------------------------------------------------------------------------
@bp.route("/<int:siparis_id>/onayla", methods=["POST"])
@rol_gerekli("sahip", "personel")
def onayla(siparis_id):
    _siparis_getir(siparis_id)
    try:
        # Bütün iş kuralı veritabanındaki fonksiyonda: stok kontrolü + düşme tek transaction.
        # Onaylayan personel formdan değil, oturumdan alınır.
        sonuc = calistir("SELECT siparis_onayla(%s, %s) AS sonuc", (siparis_id, g.kullanici["id"]),
                         donen=True)["sonuc"]
        if sonuc == "onaylandi":
            flash(f"Sipariş #{siparis_id} onaylandı, stoklar düşüldü.", "basari")
        else:
            neden = sorgu("SELECT red_nedeni FROM siparis WHERE siparis_id = %s",
                          (siparis_id,), tek=True)["red_nedeni"]
            flash(f"Sipariş #{siparis_id} reddedildi. {neden}. Hiçbir stok düşülmedi.", "uyari")
    except psycopg2.Error as e:
        flash(hata_mesaji(e), "hata")
    return redirect(url_for("siparis.detay", siparis_id=siparis_id))


def _durum_degistir(siparis_id, yeni_durum, basari_mesaji):
    try:
        calistir(
            """UPDATE siparis SET durum = %s, islem_tarihi = NOW(),
                      isleyen_personel_id = COALESCE(%s, isleyen_personel_id)
                WHERE siparis_id = %s""",
            (yeni_durum, None if rol("musteri") else g.kullanici["id"], siparis_id),
        )
        flash(basari_mesaji, "basari")
    except psycopg2.Error as e:
        # Geçersiz geçişleri (ör. iptal -> onaylandi) trigger engeller
        flash(hata_mesaji(e), "hata")
    return redirect(url_for("siparis.detay", siparis_id=siparis_id))


@bp.route("/<int:siparis_id>/iptal", methods=["POST"])
@giris_gerekli
def iptal(siparis_id):
    _siparis_getir(siparis_id)  # müşteri başkasının siparişine erişemez
    return _durum_degistir(siparis_id, "iptal", f"Sipariş #{siparis_id} iptal edildi.")


@bp.route("/<int:siparis_id>/teslim", methods=["POST"])
@rol_gerekli("sahip", "personel")
def teslim(siparis_id):
    _siparis_getir(siparis_id)
    return _durum_degistir(siparis_id, "teslim_edildi", f"Sipariş #{siparis_id} teslim edildi.")


@bp.route("/<int:siparis_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(siparis_id):
    siparis = _siparis_getir(siparis_id)
    # Onaylanmış/teslim edilmiş siparişin stok hareketi vardır; geçmiş kayıt silinmez
    if siparis["durum"] not in ("beklemede", "iptal"):
        flash("Yalnızca beklemedeki veya iptal edilmiş sipariş silinebilir.", "hata")
        return redirect(url_for("siparis.detay", siparis_id=siparis_id))
    try:
        calistir("DELETE FROM siparis WHERE siparis_id = %s", (siparis_id,))  # kalemler CASCADE
        flash(f"Sipariş #{siparis_id} silindi.", "basari")
        return redirect(url_for("siparis.liste"))
    except psycopg2.Error as e:
        flash(hata_mesaji(e, silme=True), "hata")
        return redirect(url_for("siparis.detay", siparis_id=siparis_id))
