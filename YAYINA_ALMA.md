# Yayına alma (Render + HTTPS)

Uygulama [Render](https://render.com) üzerinde ücretsiz olarak yayınlanır. Render, `https://kirtasiye-xxxx.onrender.com`
gibi bir adres ve otomatik HTTPS sertifikası verir. Toplam süre yaklaşık 20 dakikadır.

> **Not:** Render'ın ücretsiz PostgreSQL veritabanı 30 gün sonra silinir. Bu yüzden yayına almayı
> final sunumundan **1–2 hafta önce** yapın. Ücretsiz web servisi 15 dakika kullanılmayınca uyur;
> ilk açılış 30–60 saniye sürebilir. Sunumdan birkaç dakika önce adresi bir kez açın.

## 1. Kodu GitHub'a yükleyin

Repo zaten GitHub'daysa bu adımı atlayın. `.env` dosyası `.gitignore` içinde olduğu için şifreniz yüklenmez.

## 2. Render hesabı açın

render.com → *Get Started* → **GitHub ile giriş**. Render'ın reponuzu görmesine izin verin.

## 3. Blueprint ile servisleri oluşturun

1. Render panelinde **New + → Blueprint**.
2. Repoyu seçin. Render, repodaki `render.yaml` dosyasını okur ve iki şey oluşturacağını gösterir:
   - `kirtasiye-db` (PostgreSQL)
   - `kirtasiye` (web servisi)
3. **Apply** deyin. İlk kurulum 3–5 dakika sürer.

`render.yaml` şunları otomatik ayarlar: veritabanı adresi (`DATABASE_URL`), rastgele `SECRET_KEY`,
`HTTPS_ZORUNLU=1` (güvenli çerez + HSTS) ve başlatma komutu (`gunicorn app:app`).

## 4. Veritabanını kurun (tablolar, trigger'lar, örnek veri)

Render'daki veritabanı boş gelir. İki yoldan birini seçin:

**Yol A: Kendi bilgisayarınızdan script ile (önerilen)**

1. Render panelinde `kirtasiye-db` → **Connect** → **External Database URL** değerini kopyalayın.
2. VS Code terminalinde (PowerShell), proje klasöründe, sanal ortam açıkken:
   ```
   $env:DATABASE_URL="buraya-kopyaladiginiz-adres"
   python veritabani_kur.py
   ```
   Adres tırnak içinde olmalı.
   `Hazır: 8 ürün, 7 kullanıcı.` yazısını görmelisiniz.
3. Terminali kapatın (ya da `Remove-Item Env:DATABASE_URL` ile temizleyin). Yoksa yerel uygulamanız da Render'a bağlanır.

**Yol B: pgAdmin ile**

1. pgAdmin → *Register → Server*. Bağlantı bilgilerini Render panelindeki **Connections** bölümünden girin
   (Host, Port, Database, Username, Password). *SSL mode*: `require`.
2. Query Tool'da sırayla `01_sema.sql`, `02_ornek_veri_ve_sifirla.sql`, `03_indexler.sql` dosyalarını çalıştırın.

## 5. Kontrol edin

1. Render panelinde `kirtasiye` servisinin adresini açın. Giriş sayfası **https://** ile açılmalı ve
   adres çubuğunda kilit simgesi görünmeli.
2. `sahip@kirtasiye.test` / `Demo1234` ile giriş yapın.
3. Sunum için kontrol listesi:
   - [ ] Adres `https://` ile başlıyor, kilit simgesi var
   - [ ] Üç rolle giriş yapılabiliyor
   - [ ] Sipariş 5 onaylanıyor, sipariş 6 reddediliyor
   - [ ] Raporlar sayfasında grafik görünüyor

## Güncelleme

GitHub'a her `git push` yaptığınızda Render uygulamayı otomatik olarak yeniden yayınlar.
Sunumdan önce örnek veriyi sıfırlamak için: `python veritabani_kur.py --sifirla` (DATABASE_URL Render adresi olacak şekilde).

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| Sayfa “Application error” veriyor | Render → servis → **Logs**. Çoğunlukla veritabanı kurulmamıştır (4. adım) |
| Giriş yapınca tekrar giriş sayfası geliyor | Adresi `https://` ile açtığınızdan emin olun (güvenli çerez yalnızca HTTPS'te çalışır) |
| `relation "urun" does not exist` | 4. adım yapılmamış |
| İlk açılış çok yavaş | Ücretsiz servis uykudan uyanıyor; 1 dakika bekleyin |
