# MacPad 2.1 — macOS için Notepad++ tarzı gelişmiş editör

Notepad++'ın düzenleme motoru **Scintilla** (QScintilla) + **PyQt6** ile yazıldı.
Apple Silicon ve Intel Mac'lerde, macOS 11 ve üstünde çalışır.

## Kurulum

```bash
cd MacPad
chmod +x run.sh build_app.sh

./run.sh                 # hemen dene (ilk seferde bağımlılıkları kurar)
./build_app.sh           # dist/MacPad.app üretir
cp -R dist/MacPad.app /Applications/
```

İlk açılışta "geliştirici doğrulanamadı" uyarısı çıkarsa: **MacPad.app → sağ tık → Aç**.

## Menüler (Notepad++ düzeni)

**Dosya · Düzen · Ara · Görünüm · Kodlama · Diller · Ayarlar · Araçlar · Makrolar · Çalıştır · Eklentiler · Pencereler · ?**

| Özellik | Açıklama |
|---|---|
| Araç çubuğu | Notepad++ sırasıyla ikonlar: dosya, pano, geri al, bul, yakınlaştır, senkron kaydırma, kaydırma/semboller, paneller, izleme, makro, çalıştır |
| Sekmeler | Mavi disk = kayıtlı, kırmızı disk = değişmiş, gri disk = salt okunur · sabitleme 📌 · orta tık kapat · çift tık yeni sekme · zengin sağ tık menüsü |
| İki görünüm | Diğer görünüme **taşı** / **klonla** (aynı belge iki yerde), yan yana veya alt alta, senkron dikey/yatay kaydırma |
| Paneller | Klasör Çalışma Alanı, Fonksiyon Listesi (30+ dil), Belge Haritası, Belge Listesi, Arama Sonuçları, Çıktı |
| Bul / Değiştir | Normal / Genişletilmiş / Regex · tümünü işaretle + yer imi koy · tüm açık belgelerde · Dosyalarda Bul · **Artımlı arama çubuğu** (⌘⌥I) |
| Yer imleri | Kenar boşluğuna tıkla veya ⌘F2 · F2 / ⇧F2 gezin · imli satırları kes/kopyala/sil, tersine çevir |
| Makrolar | Kaydet / durdur / oynat, N kez veya dosya sonuna kadar çalıştır, adla kaydet |
| **Dikey (sütun) seçim** | ⌥ + sürükle (satır sonunun ötesine de) · **Sütun Seçim Modu** (⌥⇧B, araç çubuğunda) açıkken normal sürükleme ve ⇧ + ok tuşları dikey seçer · ⌥⇧ + ok/Home/End/PgUp/PgDn ile klavyeden genişletme · seçilen bloğa yazınca tüm satırlara yazılır · durum çubuğunda `Blok: 9 satır × 10 sütun` · ⌥⇧I seçili satırların sonuna imleç |
| Çoklu imleç | ⌘ + tık, ⌥ + sürükle (sütun), ⇧⌘D sonraki eşleşmeyi ekle, ⇧⌥⌘D tüm eşleşmeler |
| Sütun düzenleyici | ⌥C — metin veya artan sayı (ondalık/hex/sekizlik/ikilik, sıfır doldurma) |
| Çalıştır | F5 komut penceresi (`$(FULL_CURRENT_PATH)` vb.), ⌃R dosyayı çalıştır (Python, Node, Bash, PHP, Go, Swift, C/C++…) çıktı panelinde, tarayıcıda aç |
| Araçlar | MD5/SHA-1/SHA-256/SHA-512 (metin ve dosya), Base64, URL, HTML, HEX, JSON biçimlendir/sıkıştır/doğrula, XML biçimlendir, **Karşılaştır** (yan yana + fark sekmesi), UUID |
| Arayüz | Modern arayüz: düz sekmeler + vurgu çizgisi, ince kaydırma çubukları, yuvarlak köşeli menü/diyaloglar, tema renginde durum çubuğu, çizgi ikon seti (Tercihler'den "Renkli" Notepad++ ikonlarına veya macOS yerel görünümüne dönülebilir), ok tipi katlama işaretleri |
| Temalar | **MacPad Açık**, **MacPad Koyu**, Notepad++ Klasik, GitHub Açık, Solarized, Obsidian, Monokai, Dracula, One Dark, Zenburn, Derin Siyah · Stil Yapılandırıcı önizlemeli |
| Ayarlar | Sekmeli Tercihler, **Kısayol Eşleyici** (tüm kısayollar değiştirilebilir, çakışma uyarısı) |
| Eklentiler | `plugins/*.py` Python eklentileri (örnek eklenti otomatik oluşturulur) |
| Kodlama | UTF-8, BOM, UTF-16, **Windows-1254**, ISO-8859-9… dönüştür / yeniden yorumla · CRLF/LF/CR |
| Diğer | Oturum + kaydedilmemiş değişiklik yedeği, belge izleme (tail -f), salt okunur, otomatik parantez kapatma, akıllı vurgulama, kenar sütunu, belge özeti, dikkat dağıtmayan mod, yazdırma |

## Eklenti yazmak

`Eklentiler → Eklenti Klasörünü Aç` içine bir `.py` dosyası koyun:

```python
PLUGIN_NAME = "Eklentim"

def register(api):
    api.add_command("Merhaba ekle", lambda: api.insert("Merhaba!"), "Ctrl+Alt+H")
```

API: `text()`, `set_text()`, `selected_text()`, `replace_selection()`, `insert()`, `file_path()`,
`new_document()`, `open_file()`, `message()`, `status()`, `editor()` (ham QScintilla nesnesi).

## Proje yapısı

```
MacPad/
├── main.py              giriş noktası (Finder "Birlikte Aç" desteği)
├── macpad/
│   ├── window.py        ana pencere, iki görünüm, menüler, araç çubuğu, oturum
│   ├── editor.py        editör: tema, yer imleri, satır işlemleri, otomatik kapatma
│   ├── panels.py        klasör, fonksiyon listesi, belge haritası, belge listesi, çıktı
│   ├── tools.py         dönüştürücüler, sütun düzenleyici, kısayol eşleyici, stil, tercihler
│   ├── dialogs.py       Bul/Değiştir/Dosyalarda Bul, artımlı arama çubuğu
│   ├── search.py        arama motoru + arka plan dosya tarayıcı
│   ├── themes.py        renk temaları
│   ├── icons.py         araç çubuğu ikonları (SVG, modern + renkli)
│   ├── style.py         modern arayüz teması (QSS)
│   ├── plugins.py       eklenti sistemi
│   ├── languages.py     dil tanımları
│   ├── results.py       arama sonuçları paneli
│   ├── textio.py        kodlama / satır sonu
│   └── config.py        ayarlar
├── MacPad.spec · build_app.sh · run.sh · requirements.txt
```

Ayarlar ve oturum: `~/Library/Application Support/Cihan/MacPad/` (eklentiler `plugins/` altında).

## Güvenlik (2.1.1)

- Çalıştır menüsü: dosya adları ve `$(...)` değişkenleri kabuk için tırnaklanır (komut enjeksiyonu yok).
- Kayıt: geçici dosya `mkstemp` ile açılır; symlink saldırısı yok, dosya izinleri (ör. 0600), sembolik ve sabit bağlantılar korunur.
- Çöp kutusu: AppleScript yerine Qt API kullanılır (dosya adıyla betik enjeksiyonu yok).
- Oturum yedekleri kaydedilmemiş metin içerir: klasör 700, dosyalar 600.
- Eklentiler yalnızca size aitse ve başkaları yazamıyorsa yüklenir; Tercihler → Yedekleme'den tamamen kapatılabilir.
- XML biçimlendirici DTD/ENTITY içeren belgeleri reddeder (entity bombası).
- Mesaj kutuları ve ipuçları dosya adlarındaki HTML'i yorumlamaz.

Bilinçli olarak güvenilen alanlar: eklentiler ve "Çalıştır" komutları sizin yetkinizle kod çalıştırır —
yalnızca güvendiğiniz eklentileri kurun. Uygulama Apple tarafından imzalanmamıştır (yerel ad-hoc imza).

## Apple imzası (Developer ID) ve onay (notarization)

Şirket bilgisayarlarındaki yetki denetim yazılımları ve macOS Gatekeeper imzasız uygulamaları engeller.
Uygulamayı yayıncı adınızla imzalamak için:

1. **Apple Developer Program** üyeliği (developer.apple.com, yıllık 99 $) alın.
2. Xcode → Settings → Accounts → Manage Certificates → **Developer ID Application** sertifikası oluşturun,
   Anahtar Zinciri'nden **.p12** olarak dışa aktarın (bir parola belirleyin).
3. appleid.apple.com → Oturum Açma ve Güvenlik → **Uygulamaya özel parola** oluşturun.
4. GitHub deposunda **Settings → Secrets and variables → Actions → New repository secret** ile ekleyin:

| Secret | Değer |
|---|---|
| `MACOS_CERT_P12` | `base64 -i sertifika.p12 \| pbcopy` çıktısı |
| `MACOS_CERT_PASSWORD` | .p12 parolası |
| `APPLE_ID` | Apple kimliği e-postası |
| `APPLE_TEAM_ID` | 10 karakterlik Team ID (developer.apple.com → Membership) |
| `APPLE_APP_PASSWORD` | 3. adımdaki uygulamaya özel parola |

5. **Actions → macOS derleme + DMG → Run workflow**. DMG'ler imzalanıp Apple onayından geçirilerek
   Release'teki imzasız dosyaların yerine yüklenir.

Yerelde imzalamak için: `SIGN_IDENTITY="Developer ID Application: Ad (TEAMID)" ./build_app.sh`
ve `APPLE_ID=… APPLE_TEAM_ID=… APPLE_APP_PASSWORD=… SIGN_IDENTITY=… ./make_dmg.sh`
