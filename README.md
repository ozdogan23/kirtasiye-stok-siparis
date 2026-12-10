# Küçük İşletme Stok ve Sipariş Takibi

Web Programlama ve Veritabanı Sistemleri · Proje 5 · Pınar Özdoğan (230304040)

Bir kırtasiyenin tedarikçi alımlarını ve müşteri siparişlerini stok üzerinden yöneten web uygulaması.
Sipariş onaylandığında stok otomatik düşer; stok yetmezse sipariş otomatik reddedilir.

**Teknolojiler:** Flask · PostgreSQL · psycopg2 (parametreli sorgular) · Jinja2 · werkzeug.security · Chart.js

## Kurulum (Windows)

1. PostgreSQL'de `kirtasiye` veritabanı kurulu olmalı. Kurulu değilse pgAdmin'de sırayla
   `veritabani/01_sema.sql` ve `veritabani/02_ornek_veri_ve_sifirla.sql` dosyalarını çalıştırın.
2. Proje klasöründe bir terminal açıp sanal ortam kurun:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. `.env.example` dosyasını kopyalayıp adını `.env` yapın ve `DB_PASSWORD` satırına
   pgAdmin şifrenizi yazın.
4. Uygulamayı başlatın:
   ```
   python app.py
   ```
5. Tarayıcıda `http://127.0.0.1:5000` adresini açın.

> **Önemli:** Eski örnek veride şifre hash'leri temsiliydi. Giriş yapabilmek için
> `veritabani/02_ornek_veri_ve_sifirla.sql` dosyasını pgAdmin'de bir kez çalıştırın.

### Demo hesaplar (hepsinin şifresi `Demo1234`)

| Rol | E-posta |
|---|---|
| İşletme sahibi | sahip@kirtasiye.test |
| Personel | ayse@kirtasiye.test, can@kirtasiye.test |
| Müşteri | zeynep@ornek.test, ali@ornek.test, elif@ornek.test, burak@ornek.test |

## Klasör yapısı

```
app.py              Uygulama, ayarlar, güvenlik başlıkları, ana sayfa, hata sayfaları
db.py               Veritabanı bağlantısı, sorgu yardımcıları, hata mesajları
dogrulama.py        Sunucu tarafı form doğrulama
yetki.py            Oturum, rol kontrolü (dekoratörler), CSRF koruması
routes/             Her varlığın route'ları (Blueprint)
  auth.py           Kayıt ol, giriş, çıkış
  kullanici.py      Kullanıcı yönetimi (işletme sahibi)
  kategori.py       Kategori CRUD
  urun.py           Ürün CRUD + stok hareketleri
  tedarikci.py      Tedarikçi CRUD + alım geçmişi
  stok.py           Stok girişi + filtrelenebilir hareketler
  siparis.py        Sipariş oluşturma, onay, iptal, teslim
  musteri.py        Müşteri listesi ve sipariş geçmişi
  rapor.py          Kritik stok, aylık giriş-çıkış, tedarikçi, en çok satanlar
templates/          Jinja2 şablonları (base.html'den miras alır)
static/             CSS, app.js ve Chart.js
veritabani/         Şema ve örnek veri SQL dosyaları
```

## Aşama 3 kapsamı

| Rubrik maddesi | Uygulamadaki karşılığı |
|---|---|
| Ana varlıklar için CRUD | Kategori, ürün, tedarikçi: listele / detay / ekle / düzenle / sil. Sipariş: oluştur / listele / detay / durum değiştir / sil |
| Parametreli sorgular | Tüm SQL'ler `%s` yer tutucusu ile; kullanıcı girdisi SQL metnine eklenmez |
| Route / form düzeni | Blueprint'ler, GET ile form gösterme, POST ile kaydetme, kaydettikten sonra yönlendirme |
| Hata yönetimi | UNIQUE / FOREIGN KEY / CHECK / trigger hataları Türkçe mesaja çevrilir; 404 ve 500 sayfaları |
| Kod organizasyonu | Veritabanı, doğrulama ve route'lar ayrı dosyalarda |

### İş kuralları nerede?

- **Stok senkronizasyonu:** `stok_hareketi` tablosuna yazılan her satır, `trg_stok_guncelle`
  trigger'ı ile ürün stoğunu günceller. Uygulama stok sayısını hiçbir zaman doğrudan değiştirmez.
- **Sipariş onayı:** `siparis_onayla()` veritabanı fonksiyonu çağrılır. Stok yeterliyse stok düşer;
  bir kalem bile yetmezse sipariş reddedilir ve hiçbir stok düşmez.
- **Durum makinesi:** `trg_durum_gecisi` trigger'ı geçersiz geçişleri engeller (ör. iptal → onaylandı).
- **Sipariş anındaki fiyat:** Yeni siparişte birim fiyat formdan değil, ürünün o anki fiyatından alınır.
- **Transaction:** Yeni sipariş ve kalemleri tek transaction'da kaydedilir; biri başarısız olursa hiçbiri kaydedilmez.

## Aşama 4 kapsamı

| Rubrik maddesi | Uygulamadaki karşılığı |
|---|---|
| Register / login / logout / session | `/kayit` müşteri hesabı açar (kullanici + musteri tek transaction'da). `/giris` oturum açar, `/cikis` oturumu siler. Oturum 8 saat geçerli |
| Rol bazlı yetkilendirme | `@rol_gerekli("sahip")` gibi dekoratörler; yetkisiz sayfa 403 döner. Müşteri yalnızca kendi siparişlerini görür, başkasınınkini açmaya çalışırsa 404 alır |
| Şifre hashleme | `werkzeug.security.generate_password_hash` (scrypt + rastgele salt), girişte `check_password_hash` |
| SQL Injection | Tüm sorgular parametreli (`%s`) |
| XSS | Jinja2 otomatik escape; `|safe` hiç kullanılmadı; Content-Security-Policy başlığı yalnızca kendi script dosyalarımıza izin verir |
| Ek önlemler | CSRF token (her formda), HttpOnly + SameSite çerez, açık yönlendirme koruması, girişte hangi bilginin yanlış olduğu söylenmez |

### Kim ne yapabilir?

| İşlem | Sahip | Personel | Müşteri |
|---|:-:|:-:|:-:|
| Ürünleri görme | ✓ | ✓ | ✓ (maliyet ve kritik seviye gizli) |
| Ürün / kategori / tedarikçi ekleme, düzenleme, silme | ✓ | | |
| Stok girişi, stok hareketleri, tedarikçi alım geçmişi | ✓ | ✓ | |
| Sipariş verme | ✓ (müşteri adına) | ✓ (müşteri adına) | ✓ (kendi adına) |
| Sipariş onaylama, teslim | ✓ | ✓ | |
| Siparişi iptal etme | ✓ | ✓ | yalnız kendi bekleyen siparişi |
| Raporlar, kullanıcı yönetimi | ✓ | | |

## Sonraki aşamalar

- **Aşama 5:** SQLAlchemy ORM'e geçiş, REST API (`/api/urunler`, `/api/siparisler`), Postman testleri
- **Aşama 6:** HTTPS ile yayına alma
