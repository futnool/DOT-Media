# DOT Media v2.1.0 — NEBULA REFINED (RC1)

> **Test adayı:** Bu belge bir sürüm hazırlığıdır. v2.1.0 kaynak paketi henüz bu dala aktarılmadı. Windows uçtan uca testleri yapılmadı; kararlı sürüm olarak yayınlamayın.

## Kaynak pakette hazırlanan değişiklikler
- Instagram profil JSON bozulması için yedekten kurtarma yaklaşımı.
- Toplu indirme ses/video türü ve kalite seçiminin iş başında sabitlenmesi.
- Aktif indirme varken güncelleme kurulumunun engellenmesi.
- Arayüz, geçmiş, tema ve pencere tercihlerinin AppData ile korunması.
- Ses seviyesi, efekt ve animasyon tercihlerinin `dot_delight_v173` kalıcı ayar listesine eklenmesi; varsayılan %30 yerine seçilen %100'ün yeniden açılışta korunmasının hedeflenmesi.
- Tekli indirme menü kalabalığının azaltılması.
- Sürüm etiketlerinin 2.1.0 olarak eşitlenmesi.

## Test listesi
- [ ] Ses %100 → uygulamayı kapat/aç → %100 kalıyor mu?
- [ ] WebView/localStorage sıfırlanınca AppData geri yükleniyor mu?
- [ ] Profil JSON kurtarma ve veri kaybı olmaması
- [ ] MP3 toplu indirme ve yeniden deneme
- [ ] Aktif indirmede güncellemenin engellenmesi
- [ ] Önceki sürümden veri taşıma ve geri dönüş
- [ ] Windows kurulum EXE üretimi ve temiz makine testi

## Önemli
Bu PR yalnızca hazırlık ve test dokümantasyonunu ekler. Kaynak kodun ZIP ile aynı hale getirilmesi, bağımsız doğrulama ve testler tamamlanmadan birleştirmeyin.
