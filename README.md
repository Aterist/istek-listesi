# İstek listesi

Fırat'ın hediye listesi. Sayfa GitHub Pages'te yayınlanıyor; fiyatlar her sabah 10:00'da mağazaların kendi sayfasından kontrol ediliyor.

- **Fiyatlar:** Mağaza TL gösteriyorsa o fiyat kullanılır. Dolar gösteriyorsa günün TCMB döviz satış kuruyla TL'ye çevrilir.
- **Bildirim:** Bir ürünün fiyatı düşerse ya da tükenmiş bir ürün yeniden stoğa girerse depoda bir issue açılır ve sana atanır. GitHub uygulamasında bildirimlerin açıksa telefonuna düşer.
- **Okunamayan ürünler:** Amazon gibi otomatik okumaya izin vermeyen sitelerde fiyat okunmaz, son bilinen fiyat sayfada kalır. Bir sayfa okunamazsa iş durmaz, o ürün "okunamadı" diye işaretlenir.

- **Görseller:** Ürünün görseli de fiyatla birlikte mağaza sayfasından bulunur ve mağazanın kendi adresinden gösterilir. Bulunamazsa kartta hediye simgesi durur.

## Ürün eklemek ve çıkarmak (telefondan)

1. Sayfayı bir kez `https://aterist.github.io/istek-listesi/#duzenle` adresiyle aç. Tuşlar o cihazda görünür kalır; ziyaretçiler görmez.
2. **Ürün ekle** ya da üründeki **Listeden çıkar** tuşuna bas.
3. Açılan GitHub sayfasında **Create** düğmesine bas. Bir iki dakika içinde liste yenilenir, sonuç da aynı yere cevap olarak yazılır.

Çıkarılan ürünler silinmez, `cikarilanlar.json` dosyasında durur; sayfadaki **Çıkarılanlar** tuşundan geri alınır.

**Güvenlik:** Tuşların gizli olması bir önlem değildir. Asıl önlem, isteği yalnızca depo sahibinin GitHub hesabıyla açabilmesidir: başka birinin açtığı issue ne iş akışını çalıştırır ne de `scripts/liste_istekleri.py` tarafından okunur. Sayfada şifre ya da anahtar yoktur.

## Elle düzenlemek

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

Mağaza dolar gösteriyorsa `"para_birimi": "USD"` yaz. Fiyat, stok, görsel ve tarih alanlarını boş bırakabilirsin; ertesi sabahki kontrol doldurur. Hemen görmek istersen **Actions → Fiyat kontrolü ve yayın → Run workflow** ile elle çalıştır.

Mağaza fiyatı KDV hariç gösteriyorsa kayda `"kdv_ekle": 20` ekle. Bir ürünü hiç kontrol ettirmek istemiyorsan `"atla": true` ekle. Görseli kendin vermek istersen `"gorsel": "https://..."` ile birlikte `"gorsel_elle": true` yaz.

## Kurulum (bir kerelik)

1. **Settings → Pages → Build and deployment → Source** alanında **GitHub Actions**'ı seç.
2. **Actions** sekmesinde iş akışlarını etkinleştir, sonra **Fiyat kontrolü ve yayın → Run workflow** ile bir kez çalıştır.
3. Sayfa adresi: `https://<kullanıcı-adın>.github.io/istek-listesi/`

GitHub, 60 gün boyunca hiç değişiklik olmayan depolarda zamanlanmış işleri durdurur. Günlük kontrol her gün `items.json`'a yazdığı için bu normalde olmaz; olursa Actions sekmesinden yeniden açman yeter.
