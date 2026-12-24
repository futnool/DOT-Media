# DOT Media GitHub Actions kurulumu 💙

1. GitHub üzerinde **Public** bir `DOT-Media` deposu oluştur.
2. Bu ZIP içindeki **klasörün içeriğini** (app.py, index.html, installer, .github vb.) deponun **köküne** yükle. `.github` gizli klasörünü de yüklediğinden emin ol. GitHub web arayüzü gizli klasörleri toplu yüklemede atlayabilir; GitHub Desktop veya git kullanmak daha güvenilir.
3. Depoda **Settings → Actions → General → Workflow permissions** altında **Read and write permissions** seçili olmalı (repo politikası izin veriyorsa). Alternatif olarak workflow permissions yetkisini ayarla.
4. İlk otomatik derleme için **v1.9.5** etiketiyle bir tag oluşturup GitHub'a push et. Tag, `app.py` ve `installer/DOT_BUNO_Setup.iss` içindeki sürümle **aynı** olmalı.
5. **Actions → DOT Media Windows Release** çalışmasını takip et. Başarılı olursa **Releases** altında `DOT-Media-Setup-v1.9.5.exe` ve `.sha256` oluşur.
6. Yeni sürümde kod ve sürüm numaralarını değiştir; `v1.9.6` gibi yeni bir tag gönder. EXE otomatik üretilir.

## Önemli
- v1.9.5 sürümündeki güncelleme kontrolü **yalnızca daha yeni** sürümleri sunar. Gerçek uygulama içi güncelleme testi için **v1.9.4** kurulu olmalı ve v1.9.5 Release'i yayımlanmış olmalı; veya v1.9.5 kurulu iken v1.9.6 Release'i oluştur.
- Uygulama içinden Ayarlar → Update Center bölümüne `kullanici/DOT-Media` biçiminde depo adresini kaydet.
- GitHub Actions derlemesi Windows üzerinde denenmelidir; bu ZIP'in hazırlanması derlemenin GitHub'da kesin başarılı olacağını garanti etmez.
- Güvenlik için GitHub hesabına giriş bilgilerini veya erişim token'ını sohbet üzerinden gönderme.
- İş akışı etiket (`vX.Y.Z`) ile tetiklenir. Sadece kod dosyası yüklemek yeni Release oluşturmaz.
