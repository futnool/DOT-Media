# DOT Media v1.8.3 — Windows Kurulum Paketi

Bu ZIP **hazır Setup.exe değil**, Windows üzerinde tek kurulum EXE'si üreten kaynak pakettir.

## Nasıl oluşturulur?
1. Windows 10/11 x64 üzerinde Python 3.10+ ve [Inno Setup 6](https://jrsoftware.org/isinfo.php) kur.
2. ZIP'i çıkar. `KURULUM_EXE_OLUSTUR.bat` dosyasını çift tıkla.
3. Bağımlılıklar ve PyInstaller kurulacak, ardından Inno Setup kurulum EXE'sini üretecek.
4. `release/DOT-Media-Setup-v1.8.3.exe` dosyasını internette paylaşabilirsin.

Kurulum sihirbazı Türkçe, masaüstü/Başlat menüsü kısayolu ve Windows uygulama kaldırma desteği içerir. Kullanıcı bilgisayarında Python kurulumu gerekmez. Uygulama indirilenleri `Downloads/DOT` altında tutar; kaldırıcı bu kişisel dosyaları silmez.

### FFmpeg
Video/ses dönüşümü için Windows FFmpeg'in `ffmpeg.exe` ve `ffprobe.exe` dosyalarını derlemeden önce bu klasöre koyabilirsin. Lisans ve dağıtım koşullarını kontrol et. Olmadan da kurulum oluşur fakat ilgili dönüşümler çalışmayabilir.

### Yayın öncesi
- Temiz bir Windows 10/11 makinede kurulum, açılış, indirme, dönüştürme ve kaldırma testlerini yap.
- Windows WebView2 Runtime gerekebilir; Windows 11'de genellikle bulunur.
- İmzasız EXE Windows SmartScreen uyarısı gösterebilir; kod imzalama önerilir.
- Setup.exe bu Linux ortamında üretilmedi ve Windows'ta test edilmedi.

## Marka güncellemesi
Resmî ad DOT Media. BÜNO yalnızca Hakkında bölümünde geliştirici kredisi olarak görünür. Önceki sürümün Inno Setup AppId değeri korunmuştur. Yeni sürümü yayımlamadan önce Windows üzerinde kurulum ve yükseltme testi yapın.


## v1.8.5 düzeltmesi
- Beyaz Windows başlık çubuğu kaldırıldı; koyu özel başlık çubuğu ve pencere kontrolleri eklendi.
- Hikâye ön izleme penceresi sayfa hiyerarşisinden ayrılarak ekran ortasına sabitlendi; kapatma butonu görünür ve Escape ile kapanabilir.
- Windows için yeniden EXE derlemek gerekir: KURULUM_EXE_OLUSTUR.bat.


## v1.8.6
- Pencere üst çubuğu sayfa kaydırıldığında sabit kalır.
- Sol menü 42px üst çubuğun altında sabitlenir.


v1.8.7: Sabit başlık çubuğu viewport üstüne taşındı, içerik için 42px güvenli alan ayrıldı, sol menü konumu düzeltildi.

## v1.8.8
- r.rednote.com/o/ kısa paylaşım bağlantıları tanınır; indirme öncesi yönlendirme çözülür.
- Pinterest (pinterest.com ve pin.it) butonu, otomatik algılama, toplu kuyruk ve galeri filtresi eklendi.
- RedNote/Pinterest medya erişimi platform kısıtlamalarına bağlıdır.
\n\n## v1.8.9 — Sade Ana Sayfa\nAna sayfada sadece platform tanıtımı ve tekli indirme alanı. Toplu indirme, hikâyeler, kuyruk/geçmiş ve dosya dönüştürücü kendi sol menü sayfalarında. Var olan HTML ve JS olayları korunur.\n

## v1.8.10 — Bildirim Konumu
Bildirimler özel pencere başlığının 16px altında görünür; üst çubukla çakışmaz.


## v1.9.0 STABILITY CENTER
- Kontrol Merkezi: hataları sınıflandırma, yeniden deneme, bildirim geçmişi, rapor dışa aktarma.
- Performans: hafif mod animasyonları azaltır; toplu indirme kalitesi profilleri.
- İndirme kurtarma: yt-dlp için continuedl ve yeniden denemeler; sunucu izin verirse kaldığı yerden devam.
- Sistem tepsisi: Windows'ta isteğe bağlı pystray; kullanıcı etkinleştirmedikçe çalışmaz.
- Pano takibi: Windows'ta isteğe bağlı, desteklenen URL varlığını bildirir; otomatik indirme yapmaz.
- Galeri: dosya adına göre arama ve sıralama.
- Hata logu: Downloads/DOT/dot_media.log; raporlar aynı klasörde.
- Gerçek platform indirmeleri ve Windows sistem tepsisi bu ortamda canlı test edilemedi.


## v1.9.1 — Live Theme Studio
Ayarlar > Canlı Arka Plan: yerel GIF/PNG/JPG/WEBP dosyası seçme, tüm sayfalara arka plan, koyuluk, bulanıklık, GIF durdurma ve kalıcı kayıt. Dosyalar Downloads/DOT altında tutulur.


## v1.9.2 düzeltmesi
Tema paletinin `!important` arka plan kuralları canlı görseli örtüyordu. Canlı tema etkinse ana içerik şeffaflaşır; paneller yarı saydam kalır. GIF/JPG/PNG/WebP seçimini Ayarlar bölümünden yapın. 35 MB dosya sınırı vardır.

## v1.9.3
Windows büyüt / geri al düğmesinde güvenilir pencere durumu takibi ve Windows pencere olayları senkronizasyonu.


## v1.9.5 — GitHub Update Center
1. GitHub üzerinde **public** `dot-media` deposu oluştur.
2. Ayarlar → Update Center kısmına `KULLANICI/dot-media` yazıp kaydet.
3. `KURULUM_EXE_OLUSTUR.bat` ile Windows Setup EXE üret ve **v1.9.5** etiketiyle GitHub Release'e yükle.
4. Sonraki sürüm (ör. v1.9.5) için Setup EXE üret. EXE ile aynı isimde `.sha256` dosyası oluştur: PowerShell: `$f='DOT-Media-Setup-v1.9.5.exe'; (Get-FileHash $f -Algorithm SHA256).Hash.ToLower() + '  ' + $f | Set-Content ($f+'.sha256') -Encoding ascii`
5. GitHub Releases → Draft a new release → `v1.9.5` etiketi → Setup EXE ve `.sha256` dosyasını ekle → Publish.
6. Eski v1.9.5 uygulamasında Ayarlar → Güncellemeleri Kontrol Et → İndir ve Kur.
7. Yeni sürümü kurmadan önce eski DOT Media penceresini kapat. Inno Setup aynı AppId ile mevcut kurulumu günceller.

Güvenlik: Yalnızca seçili GitHub deposunun release URL'si kabul edilir. SHA-256 eşleşmezse EXE çalıştırılmaz. Ayarlar/tema `Downloads/DOT` içinde tutulur.


v1.9.5: Instagram galeri dosyaları artık her gönderi için ayrı shortcode klasörü oluşturmadan Instagram_Galeri dizinine kaydedilir. Dosya adları kullanıcı/tarih/gönderi kodu/medya sırası içerir; önceki klasörler silinmez.
