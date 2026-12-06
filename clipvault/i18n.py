"""English and Turkish. English text is the key; TR holds the Turkish for each one."""

from __future__ import annotations

import sys

LANG = {"code": "en"}
LANGUAGES = ["Auto", "English", "Türkçe"]


def system_langid() -> int:
    if sys.platform != "win32":
        return 0x0409
    try:
        import ctypes
        return ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return 0x0409


def resolve(setting: str, langid: int | None = None) -> str:
    if setting == "Türkçe":
        return "tr"
    if setting == "English":
        return "en"
    langid = system_langid() if langid is None else langid
    return "tr" if (langid & 0x3FF) == 0x1F else "en"


def set_language(code: str) -> None:
    LANG["code"] = code if code in ("en", "tr") else "en"


def is_tr() -> bool:
    return LANG["code"] == "tr"


def _(text: str, **kw) -> str:
    out = TR.get(text, text) if is_tr() else text
    return out.format(**kw) if kw else out


MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık"]
WEEKDAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

TR: dict[str, str] = {}

TR.update({
    # vault and preview
    "Open": "Aç", "Text found in this image": "Bu resimde bulunan yazı", "Paste": "Yapıştır", "Pin": "Sabitle",
    "Edit": "Düzenle", "Actions": "İşlemler", "Delete": "Sil", "Show": "Göster", "Hide": "Gizle",
    "Save  (Ctrl+S)": "Kaydet  (Ctrl+S)", "Cancel  (Esc)": "Vazgeç  (Esc)",
    "Search everything you've copied, even text in screenshots":
        "Kopyaladığın her şeyde ara, ekran görüntülerindeki yazılar dahil",
    "Keep open": "Açık tut", "Kept open": "Açık kalıyor",
    "Stay open when you click elsewhere (Ctrl+T). Drag empty space to move.":
        "Başka yere tıklayınca kapanmasın (Ctrl+T). Taşımak için boş bir yerden sürükle.",
    "Menu": "Menü", "Editing. Ctrl S saves, Esc cancels.": "Düzenleniyor. Ctrl S kaydeder, Esc vazgeçer.",
    "Saved.": "Kaydedildi.", "Edit cancelled.": "Düzenleme iptal edildi.",
    "Type {trigger} in any app": "Herhangi bir uygulamada {trigger} yaz", "Unpin": "Sabitlemeyi kaldır",
    "Stays open until you press Esc.": "Esc'ye basana kadar açık kalır.",
    "Closes when you click elsewhere.": "Başka yere tıklayınca kapanır.",
    "Mark text clips with Ctrl Space first.": "Önce Ctrl Space ile yazı kayıtlarını işaretle.",
    "Pasted {n} clips together. Skipped {skipped} image(s).":
        "{n} kayıt birlikte yapıştırıldı. {skipped} resim atlandı.",
    "Mark two or more clips with Ctrl Space, in the order you want.":
        "İstediğin sırayla Ctrl Space ile iki ya da daha fazla kaydı işaretle.",
    "Paste one by one works on Windows only.": "Sırayla yapıştırma yalnızca Windows'ta çalışır.",
    "Deleted.": "Silindi.", "Nothing to save: the text is empty.": "Kaydedilecek bir şey yok: metin boş.",
    "Copy without pasting": "Yapıştırmadan kopyala", "Set up AI actions…": "Yapay zekâ işlemlerini ayarla…",
    "Added to {tag}.": "{tag} koleksiyonuna eklendi.", "Removed from the collection.": "Koleksiyondan çıkarıldı.",
    "Nothing to paste": "Yapıştırılacak bir şey yok", "Pasted as plain text": "Düz metin olarak yapıştırıldı",
    "Asking Claude: {action}…": "Claude'a soruluyor: {action}…",
    "Hidden because it looks like a {what}. Ctrl R shows it.":
        "Gizli, çünkü bir {what} gibi görünüyor. Ctrl R ile gösterebilirsin.",
    "Deleted {n} min after last use.": "Son kullanımdan {n} dk sonra silinir.",
    "mark": "işaretle", "paste together": "birlikte yapıştır", "paste one by one": "sırayla yapıştır",
    "paste": "yapıştır", "actions": "işlemler", "full view": "tam görünüm", "edit": "düzenle",
    "filter": "filtre", "compact": "küçük görünüm",
    "Pinned": "Sabitlenenler", "No snippets yet": "Henüz hazır metin yok",
    "Save text you type often, then type its shortcut anywhere. Open Menu, then Snippets.":
        "Sık yazdığın metinleri kaydet, sonra kısayolunu her yerde yaz. Menü'den Hazır metinler'e gir.",
    "Pasted.": "Yapıştırıldı.", "Copied.": "Kopyalandı.",
    "Pinned. It will never be deleted.": "Sabitlendi. Hiç silinmeyecek.", "Unpinned.": "Sabitleme kaldırıldı.",
    "Switch to the full view (Ctrl M) to edit.": "Düzenlemek için tam görünüme geç (Ctrl M).",
    "Paste {n} marked together": "İşaretli {n} kaydı birlikte yapıştır",
    "Paste {n} marked one by one": "İşaretli {n} kaydı sırayla yapıştır",
    "Open in browser": "Tarayıcıda aç", "Show in Explorer": "Gezgin'de göster", "Show as QR code": "QR kod olarak göster",
    "Collection": "Koleksiyon", "New collection…": "Yeni koleksiyon…", "New collection": "Yeni koleksiyon",
    "Name, for example Work:": "Ad, örneğin İş:", "Can't do that: {error}": "Bu yapılamıyor: {error}",
    "Your vault is empty": "Kasan boş",
    "Copy anything, anywhere. It lands here.\nPress {hk} to bring it back.":
        "Her yerde, her şeyi kopyala. Buraya düşer.\nGeri getirmek için {hk} tuşlarına bas.",
    "Pasted": "Yapıştırıldı", "Unmark": "İşareti kaldır", "Mark for pasting together": "Birlikte yapıştırmak için işaretle",
    "Paste the text in this image": "Bu resimdeki yazıyı yapıştır", "Paste as": "Şöyle yapıştır",
    "Ask Claude": "Claude'a sor", "Remove from collection": "Koleksiyondan çıkar",
    "Save as snippet…": "Hazır metin olarak kaydet…", "Done. Enter pastes it.": "Hazır. Enter ile yapıştır.",
    "Nothing pinned yet": "Henüz sabitlenen yok",
    "Select a clip and press Ctrl P to keep it here for good.":
        "Bir kayıt seç ve Ctrl P'ye bas, burada kalıcı olarak dursun.",
    "No matches": "Sonuç yok", "Nothing you've copied contains “{text}”.": "Kopyaladıklarının hiçbirinde “{text}” yok.",
    "Read text in this image": "Bu resimdeki yazıyı oku",
    "Found text in the image. Search finds it now.": "Resimde yazı bulundu. Artık aramada çıkıyor.",
    "Reading text in this image…": "Bu resimdeki yazı okunuyor…",
    # tray and app
    "Restart ClipVault now to switch the language?": "Dili değiştirmek için ClipVault şimdi yeniden başlatılsın mı?",
    "Snippets…": "Hazır metinler…", "Phone link…": "Telefon bağlantısı…", "Statistics…": "İstatistikler…",
    "Back up…": "Yedekle…", "Restore from backup…": "Yedekten geri yükle…", "Settings…": "Ayarlar…",
    "Open ClipVault": "ClipVault'u aç", "Stop paste queue": "Sırayla yapıştırmayı durdur", "Theme": "Tema",
    "Pause recording": "Kaydı duraklat", "Start with Windows": "Windows ile başlat",
    "Clear history…": "Geçmişi temizle…", "Quit": "Çıkış", "Save as snippet": "Hazır metin olarak kaydet",
    "Shortcut to type, for example ;addr:": "Yazılacak kısayol, örneğin ;adres:",
    "Saved. Type {trigger} in any app to insert it.": "Kaydedildi. Eklemek için herhangi bir uygulamada {trigger} yaz.",
    "Couldn't save the snippet: {error}.": "Hazır metin kaydedilemedi: {error}.",
    "Delete every clip except pinned ones?\nThis can't be undone.":
        "Sabitlenenler dışındaki tüm kayıtlar silinsin mi?\nBu işlem geri alınamaz.",
    "Deleted {n} clips.": "{n} kayıt silindi.", "Back up ClipVault": "ClipVault'u yedekle",
    "ClipVault backup": "ClipVault yedeği", "Backed up {n} clips to {file}.": "{n} kayıt {file} dosyasına yedeklendi.",
    "Backup failed: {error}": "Yedekleme başarısız: {error}", "Restore ClipVault backup": "ClipVault yedeğini geri yükle",
    "Couldn't restore: {error}": "Geri yüklenemedi: {error}",
    "Restored {n} clips and {s} snippets. Duplicates were skipped.":
        "{n} kayıt ve {s} hazır metin geri yüklendi. Aynı olanlar atlandı.",
    "Paste queue ready: {n} clips. Each Ctrl+V pastes the next one.":
        "Sırayla yapıştırma hazır: {n} kayıt. Her Ctrl+V sıradakini yapıştırır.",
    "Paste one by one couldn't start on this PC.": "Sırayla yapıştırma bu bilgisayarda başlatılamadı.",
    "{n} left": "{n} kaldı", "Last one": "Sonuncusu", "Paste queue finished.": "Sırayla yapıştırma bitti.",
    "{key} is used by another app. Pick another shortcut in Settings.":
        "{key} başka bir uygulama tarafından kullanılıyor. Ayarlar'dan başka bir kısayol seç.",
    "Claude's answer is ready at the top of ClipVault.": "Claude'un cevabı ClipVault'un en üstünde hazır.",
    "Couldn't start the phone link: {error}": "Telefon bağlantısı başlatılamadı: {error}",
    "Type or paste here to send it to your PC": "Bilgisayarına göndermek için buraya yaz ya da yapıştır",
    "Send to PC": "Bilgisayara gönder", "Paste from phone": "Telefondan yapıştır",
    "Send a photo or screenshot": "Fotoğraf ya da ekran görüntüsü gönder", "Copied": "Kopyalandı",
    "Long-press the box and choose Paste": "Kutuya basılı tut ve Yapıştır'ı seç", "Sent to your PC": "Bilgisayarına gönderildi",
    "Failed": "Olmadı", "Copy": "Kopyala", "Photo is on your PC's clipboard": "Fotoğraf bilgisayarının panosunda",
    "Photo received from your phone. It's on the clipboard.": "Telefondan fotoğraf geldi. Panoda hazır.",
    "Received from your phone. It's on the clipboard.": "Telefondan geldi. Panoda hazır.",
    "The phone sent a picture ClipVault can't open.": "Telefonun gönderdiği resim açılamadı.",
    "Couldn't read text in an image: {error}": "Resimdeki yazı okunamadı: {error}",
    "No system tray was found, so ClipVault can't run.": "Sistem tepsisi bulunamadı, ClipVault çalışamıyor.",
    "Tracking removed from link": "Linkteki takip kodları silindi", "Today's date": "Bugünün tarihi",
    # settings
    "Settings": "Ayarlar", "Appearance": "Görünüm", "Behaviour": "Davranış", "Privacy": "Gizlilik",
    "AI actions": "Yapay zekâ işlemleri", "Match Windows": "Windows'a uy", "Animations": "Animasyonlar",
    "Frosted glass background (Windows 10 and 11)": "Buzlu cam arka plan (Windows 10 ve 11)",
    "Compact window: list only, no preview (Ctrl+M)": "Küçük pencere: sadece liste, önizleme yok (Ctrl+M)",
    "Open ClipVault with": "ClipVault'u açan kısayol", "Paste as plain text with": "Düz metin yapıştırma kısayolu",
    "Language": "Dil", "Keep unused clips for": "Kullanılmayan kayıtları sakla", "Keep at most": "En fazla sakla",
    "Save copied images": "Kopyalanan resimleri kaydet",
    "Read the text inside copied images, so search finds screenshots":
        "Kopyalanan resimlerdeki yazıyı oku, böylece aramada ekran görüntüleri de çıksın",
    "Show page titles and icons for copied links (fetches the page)":
        "Kopyalanan linklerin sayfa başlığını ve simgesini göster (sayfayı indirir)",
    "Expand snippets as I type in any app, for example ;mail":
        "Herhangi bir uygulamada yazarken hazır metinleri aç, örneğin ;mail",
    "Keep the window open when I click elsewhere": "Başka yere tıkladığımda pencere açık kalsın",
    "Start ClipVault when Windows starts": "Windows açılınca ClipVault'u başlat",
    "Remove tracking (utm_, fbclid …) from links I copy": "Kopyaladığım linklerden takip kodlarını (utm_, fbclid …) sil",
    "API key": "API anahtarı", "Model": "Model",
    "Translate, fix, shorten or explain any clip with Claude. Paste your API key from console.anthropic.com. It is "
    "stored only on this PC, and clips are sent to the API only when you choose an AI action.":
        "Herhangi bir kaydı Claude ile çevir, düzelt, kısalt ya da açıkla. API anahtarını console.anthropic.com'dan "
        "yapıştır. Anahtar sadece bu bilgisayarda saklanır; kayıtlar yalnızca bir yapay zekâ işlemi seçtiğinde gönderilir.",
    "Hide passwords, card numbers, IBANs and API keys in the list":
        "Şifreleri, kart numaralarını, IBAN'ları ve API anahtarlarını listede gizle",
    "Delete them automatically after": "Bunları otomatik olarak şu süre sonra sil", "never": "hiçbir zaman", "min": "dk",
    "Never record from these apps, one per line": "Bu uygulamalardan hiç kayıt alma (her satıra bir tane)",
    "Passwords copied from password managers are always skipped. Pinned clips are kept forever.":
        "Şifre yöneticilerinden kopyalanan şifreler hiç kaydedilmez. Sabitlenen kayıtlar sonsuza kadar saklanır.",
    "Open data folder": "Veri klasörünü aç", "Cancel": "Vazgeç", "Save": "Kaydet", "Off": "Kapalı",
    # snippets
    "Snippets": "Hazır metinler",
    "Save text you type often and give it a shortcut. Type the shortcut in any app and it turns into the full "
    "text, or find it in ClipVault under Snippets.":
        "Sık yazdığın metinleri kaydet ve bir kısayol ver. Kısayolu herhangi bir uygulamada yazınca tam metne dönüşür; "
        "ClipVault'ta Hazır metinler altında da bulabilirsin.",
    "New snippet": "Yeni hazır metin", "My email address": "E-posta adresim", "Shortcut": "Kısayol", "Name": "Ad",
    "The text to insert": "Eklenecek metin", "Insert:": "Ekle:", "Replaced with {what}": "Yerine {what} gelir",
    "Save snippet": "Kaydet", "Done": "Tamam", "Example": "Örnek", "Hi! Today is {weekday}, {date}.":
        "Merhaba! Bugün {weekday}, {date}.", "Used {n}×": "{n} kez kullanıldı", "Can't save: {error}.": "Kaydedilemedi: {error}.",
    "today's date": "bugünün tarihi", "the current time": "şu anki saat", "the day of the week": "haftanın günü",
    "what is on the clipboard now": "panodaki metin", "where the cursor ends up": "imlecin duracağı yer",
    # stats, QR, phone
    "Statistics": "İstatistikler", "Your clipboard": "Panon", "Most used": "En çok kullanılanlar", "Close": "Kapat",
    "Last 14 days": "Son 14 gün", "Where you copy from": "Nereden kopyalıyorsun", "What you copy": "Neler kopyalıyorsun",
    "Nothing yet": "Henüz bir şey yok", "clips in your vault": "kasandaki kayıt", "times copied or pasted":
        "kez kopyalandı ya da yapıştırıldı", "copied today": "bugün kopyalanan",
    "QR code": "QR kod", "Scan with your phone": "Telefonunla okut", "This text is too long for a QR code.":
        "Bu metin QR kod için çok uzun.",
    "QR codes need the 'segno' package. Run install.bat again.": "QR kod için 'segno' paketi gerekiyor. install.bat'ı tekrar çalıştır.",
    "Phone link": "Telefon bağlantısı",
    "Copy between your phone and this PC over your Wi-Fi. No account and no cloud: the phone talks straight to "
    "this PC. Both must be on the same Wi-Fi.":
        "Telefonunla bu bilgisayar arasında Wi-Fi üzerinden kopyala. Hesap ya da bulut yok: telefon doğrudan bu "
        "bilgisayarla konuşur. İkisi de aynı Wi-Fi'da olmalı.",
    "Address": "Adres", "Connection check": "Bağlantı kontrolü",
    "Turn the phone link on to check the connection.": "Bağlantıyı kontrol etmek için telefon bağlantısını aç.",
    "Fix connection": "Bağlantıyı onar", "Check again": "Tekrar kontrol et", "Checking…": "Kontrol ediliyor…",
    "Lets phones reach ClipVault on private networks, removes Windows Firewall blocks on Python, and sets your "
    "current network to Private. Windows asks you to confirm.":
        "Telefonların özel ağlarda ClipVault'a ulaşmasına izin verir, Windows Güvenlik Duvarı'nın Python engellerini "
        "kaldırır ve şu anki ağını Özel yapar. Windows onay ister.",
    "Still nothing? Make sure the phone uses the same Wi-Fi, not mobile data or a guest network, and try the next "
    "address in the list.":
        "Hâlâ olmuyor mu? Telefonun mobil veri ya da misafir ağı değil, aynı Wi-Fi'ı kullandığından emin ol ve "
        "listedeki sonraki adresi dene.",
    "Fixing… confirm the Windows prompt, then scan the code again.":
        "Onarılıyor… Windows'un sorusunu onayla, sonra kodu tekrar okut.",
    "Windows didn't run the fix. You can allow Python in Windows Security, Firewall.":
        "Windows onarımı çalıştırmadı. Python'a Windows Güvenliği > Güvenlik Duvarı'ndan izin verebilirsin.",
    "Couldn't read the firewall settings: {error}": "Güvenlik duvarı ayarları okunamadı: {error}",
    "Open this address on your phone:": "Bu adresi telefonunda aç:", "Turn off": "Kapat", "Turn on": "Aç",
    "Phone link is off.": "Telefon bağlantısı kapalı.",
    "ClipVault answers at this address from this PC.": "ClipVault bu adreste bu bilgisayardan yanıt veriyor.",
    "ClipVault doesn't answer at this address. Pick another address above.":
        "ClipVault bu adreste yanıt vermiyor. Yukarıdan başka bir adres seç.",
    "Your network “{name}” is set to Public, so Windows blocks phones. Fix connection sets it to Private.":
        "“{name}” ağın Genel olarak ayarlı, bu yüzden Windows telefonları engelliyor. Bağlantıyı onar onu Özel yapar.",
    "Windows Firewall has {n} rule(s) blocking Python. Fix connection removes them.":
        "Windows Güvenlik Duvarı'nda Python'u engelleyen {n} kural var. Bağlantıyı onar bunları kaldırır.",
    "Nothing on this PC is blocking the phone. If it still fails, the router may keep devices apart (guest "
    "network or client isolation).":
        "Bu bilgisayarda telefonu engelleyen bir şey yok. Hâlâ olmuyorsa modem cihazları birbirinden ayırıyor "
        "olabilir (misafir ağı ya da istemci yalıtımı).",
    # day groups, kinds, filters
    "Today": "Bugün", "Yesterday": "Dün", "This week": "Bu hafta", "This month": "Bu ay",
    "Text": "Metin", "Link": "Link", "Email": "E-posta", "Colour": "Renk", "Code": "Kod", "Path": "Dosya yolu",
    "Image": "Resim", "Snippet": "Hazır metin", "All": "Tümü", "Links": "Linkler", "Images": "Resimler",
    "Colours": "Renkler", "Emails": "E-postalar", "Paths": "Dosya yolları",
    # paste-as and AI
    "UPPERCASE": "BÜYÜK HARF", "lowercase": "küçük harf", "Title Case": "Baş Harfler Büyük",
    "Trim spaces": "Baştaki ve sondaki boşlukları sil", "Join into one line": "Tek satır yap",
    "slug-for-urls": "link-icin-slug", "Format JSON": "JSON'u düzenle", "URL encode": "URL kodla",
    "URL decode": "URL kodunu çöz", "Base64 encode": "Base64 kodla", "Base64 decode": "Base64 kodunu çöz",
    "Markdown link": "Markdown linki", "Translate to English": "İngilizceye çevir",
    "Translate to Turkish": "Türkçeye çevir", "Fix spelling and grammar": "Yazım ve dilbilgisini düzelt",
    "Make it shorter": "Kısalt", "Make it more formal": "Daha resmî yap", "Summarise": "Özetle",
    "Explain": "Açıkla", "Turn into a bullet list": "Madde listesine çevir",
    # secrets
    "Card number": "kart numarası", "IBAN": "IBAN", "GitHub token": "GitHub anahtarı", "AWS key": "AWS anahtarı",
    "Slack token": "Slack anahtarı", "Google API key": "Google API anahtarı", "Stripe key": "Stripe anahtarı",
    "Token": "erişim anahtarı", "Private key": "özel anahtar", "Password": "şifre",
    "{n} clips": "{n} kayıt", "clips": "kayıt", "days": "gün",
})

TR.update({
    "Reading text…": "Yazı okunuyor…", "Keyboard shortcuts": "Klavye kısayolları", "Show the tour": "Tanıtımı göster",
    "Couldn't read the text: {error}": "Yazı okunamadı: {error}", "Text copied": "Yazı kopyalandı",
    "No text found, copied the picture": "Yazı bulunamadı, resim kopyalandı",
    "Grab text from the screen": "Ekrandan yazı yakala", "Pin to screen as a sticky note": "Ekrana not olarak iliştir",
    "Language: English": "Dil: English", "Language: Türkçe": "Dil: Türkçe",
    "{n} files or folders": "{n} dosya ya da klasör", "+{n} more": "+{n} tane daha", "folder": "klasör",
    "missing": "bulunamadı", "Solid": "Düz", "Mica (Windows 11)": "Mica (Windows 11)", "Frosted glass": "Buzlu cam",
    "Background": "Arka plan", "Grab text from the screen with": "Ekrandan yazı yakalama kısayolu",
    "Open next to the text cursor when possible": "Mümkünse yazı imlecinin yanında aç",
    "Drag over the text you want to copy. Esc cancels.": "Kopyalamak istediğin yazının üzerinden sürükle. Esc iptal eder.",
    "Back": "Geri", "Skip": "Geç", "Next": "İleri", "Start": "Başla",
    "Paste into the previous window": "Önceki pencereye yapıştır", "Copy only": "Sadece kopyala",
    "Paste that row": "O satırı yapıştır", "Mark a clip": "Kaydı işaretle",
    "Paste marked clips together": "İşaretlileri birlikte yapıştır",
    "Paste marked clips one by one": "İşaretlileri sırayla yapıştır", "All actions": "Tüm işlemler",
    "Pin or unpin": "Sabitle ya da kaldır", "Show or hide a private clip": "Gizli kaydı göster ya da gizle",
    "Keep the window open": "Pencereyi açık tut", "Compact view": "Küçük görünüm", "Next filter": "Sonraki filtre",
    "This list": "Bu liste", "Welcome to ClipVault": "ClipVault'a hoş geldin",
    "Everything you copy is saved here, even after a restart. Press {hk} anywhere to bring it back.":
        "Kopyaladığın her şey burada saklanır, bilgisayarı yeniden başlatsan bile. Geri getirmek için her yerde "
        "{hk} tuşlarına bas.",
    "Find anything": "Her şeyi bul",
    "Type a few letters. ClipVault searches text, links, code and even the words inside screenshots.":
        "Birkaç harf yaz. ClipVault yazılarda, linklerde, kodlarda, hatta ekran görüntülerinin içindeki kelimelerde arar.",
    "Paste smarter": "Daha akıllı yapıştır",
    "Mark clips with Ctrl Space to paste them together or one by one. Save text you type often as snippets like "
    ";mail.":
        "Kayıtları Ctrl Space ile işaretle, birlikte ya da sırayla yapıştır. Sık yazdığın metinleri ;mail gibi hazır "
        "metinler olarak kaydet.",
    "Press {key} and drag over any text on screen, in a video, a picture or a PDF. It lands on your clipboard.":
        "{key} tuşlarına bas ve ekrandaki herhangi bir yazının üzerinden sürükle: video, resim ya da PDF fark etmez. "
        "Yazı panona düşer.",
})

TR.update({"used {n}×": "{n} kez kullanıldı", "{n} characters": "{n} karakter", "{n} words": "{n} kelime",
           "{n} lines": "{n} satır", "1 line": "1 satır"})
