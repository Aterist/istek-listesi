# İstek listesi

Fırat'ın hediye listesi. Sayfa GitHub Pages'te yayınlanıyor; fiyatlar her sabah 09:47'de mağazaların kendi sayfasından kontrol ediliyor.

- **Fiyatlar:** Mağaza TL gösteriyorsa o fiyat kullanılır. Dolar gösteriyorsa günün TCMB döviz satış kuruyla TL'ye çevrilir.
- **Bildirim:** Bir ürünün fiyatı düşerse ya da tükenmiş bir ürün yeniden stoğa girerse depoda bir issue açılır ve sana atanır. GitHub uygulamasında bildirimlerin açıksa telefonuna düşer.
- **Okunamayan ürünler:** Amazon gibi otomatik okumaya izin vermeyen sitelerde fiyat okunmaz, son bilinen fiyat sayfada kalır. Bir sayfa okunamazsa iş durmaz, o ürün "okunamadı" diye işaretlenir.

## Ürün eklemek

`items.json` dosyasını GitHub'da aç, kalem simgesine bas ve `urunler` listesine şuna benzer bir kayıt ekle:

```json
{
  "id": "kisa-bir-ad",
  "ad": "Ürünün adı",
  "kategori": "Atölye",
  "aciklama": "Bir cümlelik açıklama.",
  "magaza": "Mağaza adı",
  "url": "https://magaza.com/urun-sayfasi",
  "para_birimi": "TRY"
}
```

Mağaza dolar gösteriyorsa `"para_birimi": "USD"` yaz. Fiyat, stok ve tarih alanlarını boş bırakabilirsin; ertesi sabahki kontrol doldurur. Hemen görmek istersen **Actions → Fiyat kontrolü ve yayın → Run workflow** ile elle çalıştır.

Mağaza fiyatı KDV hariç gösteriyorsa kayda `"kdv_ekle": 20` ekle. Bir ürünü hiç kontrol ettirmek istemiyorsan `"atla": true` ekle.

## Ürün çıkarmak

`items.json` içinde o ürünün `{ ... }` kaydını, arkasındaki virgülle birlikte sil. Kaydedince sayfa birkaç dakika içinde güncellenir.

## Kurulum (bir kerelik)

1. **Settings → Pages → Build and deployment → Source** alanında **GitHub Actions**'ı seç.
2. **Actions** sekmesinde iş akışlarını etkinleştir, sonra **Fiyat kontrolü ve yayın → Run workflow** ile bir kez çalıştır.
3. Sayfa adresi: `https://<kullanıcı-adın>.github.io/istek-listesi/`

GitHub, 60 gün boyunca hiç değişiklik olmayan depolarda zamanlanmış işleri durdurur. Günlük kontrol her gün `items.json`'a yazdığı için bu normalde olmaz; olursa Actions sekmesinden yeniden açman yeter.
