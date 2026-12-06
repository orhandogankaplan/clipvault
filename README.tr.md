# ClipVault

[English](README.md)

Windows için, kopyaladığın her şeyi hatırlayan ve bir tuşla geri getiren pano geçmişi. Her yerde **Ctrl+Shift+V**'ye bas.

Windows'un Win+V'si 25 kayıt tutar, yeniden başlatınca unutur ve arama yapamaz. ClipVault binlerce kayıt tutar, yeniden başlatınca kaybolmaz, yazdıkça arar; **kopyaladığın ekran görüntülerinin içindeki yazıları bile**.

<p align="center">
  <img src="docs/screenshots/02-search-inside-screenshots.png" width="860" alt="'access denied' araması bir hata penceresinin ekran görüntüsünü buluyor">
</p>

| | |
| --- | --- |
| ![Türkçe arayüz](docs/screenshots/10-turkish.png) | ![Resim galerisi](docs/screenshots/03-image-gallery.png) |
| ![Hazır metinler](docs/screenshots/04-snippets.png) | ![Açık tema](docs/screenshots/08-light-theme.png) |

**[Windows için indir](https://github.com/orhandogankaplan/clipvault/releases/latest)** (Python gerekmez)

## Özellikler

- **Her şeyde ara:** yazılar, linkler, kodlar, dosya yolları ve ekran görüntülerindeki yazılar (Windows'un kendi yazı tanıma özelliğiyle, internetsiz).
- **Filtreler ve koleksiyonlar:** link, kod, resim, renk, e-posta, dosya yolu ve kendi gruplarınla (İş, Okul …).
- **Hazır metinler:** `;mail` gibi bir kısayol yaz, herhangi bir uygulamada tam metne dönüşsün. `{date}`, `{time}`, `{clipboard}`, `{cursor}` alanlarıyla.
- **Birlikte ve sırayla yapıştırma:** Ctrl+Space ile işaretle; Ctrl+Enter hepsini birden, Ctrl+Q her Ctrl+V'de sıradakini yapıştırır.
- **Şöyle yapıştır:** BÜYÜK/küçük harf, tek satır, JSON, URL, Base64, Markdown linki.
- **Claude'a sor:** çevir, düzelt, kısalt, özetle, açıkla (kendi API anahtarınla).
- **Telefon bağlantısı:** QR kodu okut; telefondan bilgisayara yazı ve fotoğraf gönder, son kopyaladıklarını telefona al.
- **Düz metin yapıştırma:** Ctrl+Alt+Shift+V biçimsiz yapıştırır.
- **Temiz linkler:** kopyaladığın linklerden `utm_`, `fbclid` gibi takip kodları silinir.
- **Gizlilik:** şifre, kart numarası, IBAN ve API anahtarları tanınır, listede gizlenir ve 10 dakika sonra silinir. Şifre yöneticilerinin "kaydetme" dediği hiçbir şey kaydedilmez. Her şey bilgisayarında tek bir dosyada durur.
- **Görünüm:** varsayılan olarak Windows 11 tasarımı ve senin vurgu rengin; Riso, Glacier, Synthwave, Forest, Amber, Graphite temaları; animasyonlar, buzlu cam, küçük pencere.
- **Ekrandan yazı yakalama:** Ctrl+Alt+Shift+T'ye bas, ekrandaki herhangi bir yazının üzerinden sürükle (video, resim, PDF, hata penceresi); yazı panona gelir.
- **Yapışkan notlar:** Herhangi bir kaydı ekrana not olarak iliştir (Ctrl+N). Notlar hep üstte durur ve yeniden başlatınca geri gelir.
- **Dosyalar:** Gezgin'de kopyaladığın dosyalar da hatırlanır; kayıtları sürükleyip başka uygulamalara bırakabilirsin. Resimler galeri görünümünde açılır.
- **Türkçe ve İngilizce:** üstteki TR | EN düğmesiyle anında değiştir. İlk açılışta kısa bir tanıtım, F1 ile tüm kısayollar.
- **Windows'a özgü görünüm:** Windows 11 ikonları, Mica ya da buzlu cam arka plan; pencere yazı imlecinin hemen altında açılır.

## Kurulum

[Python 3.10 veya üstü](https://www.python.org/downloads/) gerekir (kurarken "Add python.exe to PATH" kutusunu işaretle).

1. Bu depoyu indir ve zip'i aç.
2. **install.bat**'a bir kez çift tıkla. Başlat menüsüne ve masaüstüne kısayol ekler, Windows açılınca ClipVault'u başlatır.
3. Her yerde Ctrl+Shift+V'ye bas.

**build.bat** Python gerektirmeyen `ClipVault.exe`'yi, Inno Setup kuruluysa tek tıkla kurulan `ClipVault-Setup.exe`'yi de üretir.

## Lisans

MIT
