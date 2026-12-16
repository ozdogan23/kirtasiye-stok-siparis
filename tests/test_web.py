"""Web arayüzü testleri: giriş, yetki, CRUD, iş kuralları, güvenlik."""
from werkzeug.security import check_password_hash

from conftest import db_deger, form_gonder


def stok(urun_id):
    return db_deger("SELECT stok_miktari FROM urun WHERE urun_id = %s", (urun_id,))


# --------------------------------------------------------------- Giriş ve oturum
def test_giris_yapmadan_sayfa_acilmaz(client):
    yanit = client.get("/urunler/")
    assert yanit.status_code == 302
    assert "/giris" in yanit.headers["Location"]


def test_yanlis_sifre_401(client):
    with client.session_transaction() as oturum:
        oturum["_csrf"] = "test-csrf-token"
    yanit = form_gonder(client, "/giris", {"email": "ayse@kirtasiye.test", "sifre": "yanlis"})
    assert yanit.status_code == 401
    assert "E-posta veya şifre hatalı" in yanit.get_data(as_text=True)


def test_csrf_tokensiz_form_reddedilir(sahip):
    yanit = sahip.post("/kategoriler/ekle", data={"ad": "CSRF Deneme"})
    assert yanit.status_code == 400
    assert db_deger("SELECT COUNT(*) FROM kategori WHERE ad = 'CSRF Deneme'") == 0


def test_kayit_sifreyi_hashleyerek_saklar(client):
    client.get("/kayit")
    with client.session_transaction() as oturum:
        oturum["_csrf"] = "t"
    client.post("/kayit", data={"csrf_token": "t", "ad_soyad": "Deniz Ak", "email": "deniz@ornek.test",
                                "sifre": "GizliSifre1", "sifre_tekrar": "GizliSifre1", "adres": "Siirt"})
    sifre_hash = db_deger("SELECT sifre_hash FROM kullanici WHERE email = 'deniz@ornek.test'")
    assert sifre_hash != "GizliSifre1"                       # düz metin saklanmadı
    assert check_password_hash(sifre_hash, "GizliSifre1")    # ama doğrulanabiliyor
    assert db_deger("SELECT rol FROM kullanici WHERE email = 'deniz@ornek.test'") == "musteri"


# --------------------------------------------------------------- Rol bazlı yetki
def test_personel_raporlari_goremez(personel):
    assert personel.get("/raporlar/").status_code == 403


def test_musteri_yonetim_sayfalarina_giremez(musteri):
    for adres in ("/kategoriler/", "/tedarikciler/", "/stok/giris", "/musteriler/", "/kullanicilar/"):
        assert musteri.get(adres).status_code == 403, adres


def test_musteri_baskasinin_siparisini_goremez(musteri):
    assert musteri.get("/siparisler/5").status_code == 200   # kendi siparişi
    assert musteri.get("/siparisler/6").status_code == 404   # Burak'ın siparişi


def test_musteri_siparis_onaylayamaz(musteri):
    assert musteri.post("/siparisler/5/onayla", data={"csrf_token": "test-csrf-token"}).status_code == 403
    assert db_deger("SELECT durum FROM siparis WHERE siparis_id = 5") == "beklemede"


# --------------------------------------------------------------- CRUD
def test_kategori_ekle_duzenle_sil(sahip):
    yanit = form_gonder(sahip, "/kategoriler/ekle", {"ad": "Sanat Malzemeleri"})
    assert "kategorisi eklendi" in yanit.get_data(as_text=True)
    kid = db_deger("SELECT kategori_id FROM kategori WHERE ad = 'Sanat Malzemeleri'")
    form_gonder(sahip, f"/kategoriler/{kid}/duzenle", {"ad": "Sanat ve Hobi"})
    assert db_deger("SELECT ad FROM kategori WHERE kategori_id = %s", (kid,)) == "Sanat ve Hobi"
    form_gonder(sahip, f"/kategoriler/{kid}/sil")
    assert db_deger("SELECT COUNT(*) FROM kategori WHERE kategori_id = %s", (kid,)) == 0


def test_ayni_kategori_iki_kez_eklenemez(sahip):
    yanit = form_gonder(sahip, "/kategoriler/ekle", {"ad": "Dosyalama"})
    assert "Bu kategori adı zaten var" in yanit.get_data(as_text=True)


def test_urunu_olan_kategori_silinemez(sahip):
    yanit = form_gonder(sahip, "/kategoriler/1/sil")
    assert "silinemez" in yanit.get_data(as_text=True)
    assert db_deger("SELECT COUNT(*) FROM kategori WHERE kategori_id = 1") == 1


def test_eksi_fiyatli_urun_eklenemez(sahip):
    yanit = form_gonder(sahip, "/urunler/ekle", {"kategori_id": "1", "urun_kodu": "X-1", "ad": "Deneme",
                                                 "birim": "adet", "satis_fiyati": "-5", "kritik_seviye": "1"})
    assert "Satış fiyatı en az 0 olmalı" in yanit.get_data(as_text=True)


def test_tedarikci_ekle_ve_guncelle(sahip):
    form_gonder(sahip, "/tedarikciler/ekle", {"firma_adi": "Test Kırtasiye", "aktif": "on"})
    tid = db_deger("SELECT tedarikci_id FROM tedarikci WHERE firma_adi = 'Test Kırtasiye'")
    form_gonder(sahip, f"/tedarikciler/{tid}/duzenle", {"firma_adi": "Test Kırtasiye"})  # aktif kutusu boş
    assert db_deger("SELECT aktif FROM tedarikci WHERE tedarikci_id = %s", (tid,)) is False


# --------------------------------------------------------------- İş kuralları
def test_stok_girisi_trigger_ile_stogu_artirir(personel):
    once = stok(8)
    form_gonder(personel, "/stok/giris", {"urun_id": "8", "tedarikci_id": "3", "miktar": "50",
                                          "birim_maliyet": "11"})
    assert stok(8) == once + 50
    # kaydeden, formdan değil oturumdan alındı (Ayşe = 2)
    assert db_deger("SELECT kullanici_id FROM stok_hareketi ORDER BY hareket_id DESC LIMIT 1") == 2


def test_yeterli_stokta_siparis_onaylanir_ve_stok_duser(personel):
    defter, kalem, dosya = stok(2), stok(3), stok(6)
    form_gonder(personel, "/siparisler/5/onayla")
    assert db_deger("SELECT durum FROM siparis WHERE siparis_id = 5") == "onaylandi"
    assert (stok(2), stok(3), stok(6)) == (defter - 5, kalem - 20, dosya - 2)


def test_yetersiz_stokta_siparis_reddedilir_hicbir_stok_dusmez(personel):
    kagit, toner = stok(1), stok(7)
    yanit = form_gonder(personel, "/siparisler/6/onayla")
    assert "reddedildi" in yanit.get_data(as_text=True)
    assert db_deger("SELECT durum FROM siparis WHERE siparis_id = 6") == "reddedildi"
    assert (stok(1), stok(7)) == (kagit, toner)  # kağıt yetiyordu ama o da düşmedi


def test_iptal_edilen_siparis_onaylanamaz(personel):
    form_gonder(personel, "/siparisler/7/iptal")
    yanit = form_gonder(personel, "/siparisler/7/onayla")
    assert "zaten işlenmiş" in yanit.get_data(as_text=True)
    assert db_deger("SELECT durum FROM siparis WHERE siparis_id = 7") == "iptal"


def test_musteri_kendi_adina_siparis_verir_fiyat_sunucudan_gelir(musteri):
    form_gonder(musteri, "/siparisler/yeni", {"musteri_id": "5",  # başkası adına deneme -> yok sayılır
                                              "urun_id": ["3", "3"], "miktar": ["2", "3"]})
    sid = db_deger("SELECT MAX(siparis_id) FROM siparis")
    assert db_deger("SELECT musteri_id FROM siparis WHERE siparis_id = %s", (sid,)) == 6
    # aynı ürün iki satırda -> tek kalemde birleşti; fiyat ürünün güncel fiyatı
    assert db_deger("SELECT miktar FROM siparis_kalemi WHERE siparis_id = %s", (sid,)) == 5
    assert float(db_deger("SELECT birim_fiyat FROM siparis_kalemi WHERE siparis_id = %s", (sid,))) == 12.50


# --------------------------------------------------------------- Güvenlik
def test_sql_injection_denemesi_etkisiz(sahip):
    yanit = sahip.get("/urunler/?q=' OR 1=1; DROP TABLE urun; --")
    assert yanit.status_code == 200
    assert "Ürün bulunamadı" in yanit.get_data(as_text=True)
    assert db_deger("SELECT COUNT(*) FROM urun") == 8  # tablo yerinde


def test_xss_denemesi_kacisli_gosterilir(sahip):
    form_gonder(sahip, "/kategoriler/ekle", {"ad": "<script>alert(1)</script>"})
    sayfa = sahip.get("/kategoriler/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in sayfa
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in sayfa


def test_guvenlik_basliklari(sahip):
    basliklar = sahip.get("/").headers
    assert "script-src 'self'" in basliklar["Content-Security-Policy"]
    assert basliklar["X-Frame-Options"] == "DENY"


# --------------------------------------------------------------- Ana sayfa
def test_ana_sayfa_herkese_acik(client):
    sayfa = client.get("/")
    assert sayfa.status_code == 200
    metin = sayfa.get_data(as_text=True)
    assert "Müşteri olarak kayıt ol" in metin and "Vitrinden" in metin


def test_personel_girince_panele_gider(personel):
    assert personel.get("/panel").status_code == 200
    assert "Panele git" in personel.get("/").get_data(as_text=True)


def test_musteri_panele_giremez(musteri):
    assert musteri.get("/panel").headers["Location"].endswith("/siparisler/")



def test_sifre_degistirme(personel):
    form_gonder(personel, "/hesabim/sifre", {"eski_sifre": "Demo1234", "yeni_sifre": "YeniSifre1",
                                            "yeni_sifre_tekrar": "YeniSifre1"})
    yeni_hash = db_deger("SELECT sifre_hash FROM kullanici WHERE email = 'ayse@kirtasiye.test'")
    assert check_password_hash(yeni_hash, "YeniSifre1")


def test_sahip_kullanici_rolunu_degistirir_ve_siler(sahip):
    form_gonder(sahip, "/kullanicilar/3/duzenle", {"ad_soyad": "Can Kaya", "email": "can@kirtasiye.test",
                                                   "rol": "sahip"})
    assert db_deger("SELECT rol FROM kullanici WHERE kullanici_id = 3") == "sahip"
    yanit = form_gonder(sahip, "/kullanicilar/5/sil")  # siparişi olan müşteri
    assert "silinemez" in yanit.get_data(as_text=True)
    form_gonder(sahip, "/kullanicilar/3/sil")
    assert db_deger("SELECT COUNT(*) FROM kullanici WHERE kullanici_id = 3") == 0


def test_musteri_siparisini_duzenler(musteri):
    form_gonder(musteri, "/siparisler/5/duzenle", {"urun_id": ["3", ""], "miktar": ["4", ""]})
    assert db_deger("SELECT COUNT(*) FROM siparis_kalemi WHERE siparis_id = 5") == 1
    assert db_deger("SELECT miktar FROM siparis_kalemi WHERE siparis_id = 5") == 4
