#!/usr/bin/env python3
"""Hediye listesi fiyat kontrolü.

items.json'daki her ürünün mağaza sayfasını açar, fiyatı, stok durumunu ve ürün
görselinin adresini okur,
dolar fiyatlarını günün kuruyla TL'ye çevirir ve items.json'u günceller.
Fiyatı düşen ya da stoğa geri giren ürün varsa bildirim.md dosyasını yazar;
iş akışı bu dosyayı görünce bir GitHub issue'su açar.

Yalnızca Python'un kendi kütüphanelerini kullanır.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSYA = os.path.join(KOK, "items.json")
BILDIRIM = os.path.join(KOK, "bildirim.md")
ATLANAN_SITELER = ("amazon.",)  # bu siteler otomatik okumayı engelliyor
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
ESIK = 0.005  # yüzde 0,5'ten küçük oynamaları değişim saymıyoruz


def bugun():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date().isoformat()


def indir(url, zaman=30):
    istek = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5",
    })
    with urllib.request.urlopen(istek, timeout=zaman) as yanit:
        ham = yanit.read()
        kod = yanit.headers.get_content_charset() or "utf-8"
    return ham.decode(kod, errors="replace")


# ---------- döviz kuru ----------

def kur_al():
    """USD/TRY kuru: önce TCMB, olmazsa iki ücretsiz yedek kaynak."""
    try:
        xml = indir("https://www.tcmb.gov.tr/kurlar/today.xml")
        blok = re.search(r'<Currency[^>]*CurrencyCode="USD".*?</Currency>', xml, re.S)
        deger = re.search(r"<ForexSelling>([\d.]+)</ForexSelling>", blok.group(0))
        tarih = re.search(r'Tarih="([^"]+)"', xml)
        return {"usd_try": float(deger.group(1)), "kaynak": "TCMB döviz satış",
                "tarih": tarih.group(1) if tarih else bugun()}
    except Exception as hata:
        print(f"TCMB kuru alınamadı: {hata}")
    try:
        veri = json.loads(indir("https://api.frankfurter.app/latest?from=USD&to=TRY"))
        return {"usd_try": float(veri["rates"]["TRY"]), "kaynak": "Avrupa Merkez Bankası",
                "tarih": veri.get("date", bugun())}
    except Exception as hata:
        print(f"Frankfurter kuru alınamadı: {hata}")
    try:
        veri = json.loads(indir("https://open.er-api.com/v6/latest/USD"))
        return {"usd_try": float(veri["rates"]["TRY"]), "kaynak": "open.er-api.com",
                "tarih": bugun()}
    except Exception as hata:
        print(f"Yedek kur da alınamadı: {hata}")
    return None


# ---------- sayfa okuma ----------

SATIR_ICI = ("b", "strong", "sup", "sub", "small", "em", "i", "u")


class Ayiklayici(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.jsonld, self.meta, self.parcalar = [], {}, []
        self.h1 = None
        self._yer = []
        self._h1_icinde = False
        self._h1_metin = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            anahtar = a.get("property") or a.get("itemprop") or a.get("name")
            if anahtar and a.get("content") is not None:
                self.meta.setdefault(anahtar.lower(), a["content"])
        elif tag in ("span", "div", "data", "strong", "b", "p") and a.get("itemprop") in ("price", "lowprice"):
            deger = a.get("content") or a.get("value")
            if deger:
                self.meta.setdefault("itemprop:price", deger)
        if tag in ("script", "style", "noscript", "template"):
            self._yer.append((tag, a.get("type", "")))
        if tag == "h1" and self.h1 is None:
            self._h1_icinde = True
        if tag not in SATIR_ICI:
            self.parcalar.append(" ")

    def handle_endtag(self, tag):
        if tag not in SATIR_ICI:
            self.parcalar.append(" ")
        if self._yer and self._yer[-1][0] == tag:
            self._yer.pop()
        if tag == "h1" and self._h1_icinde:
            self._h1_icinde = False
            self.h1 = " ".join("".join(self._h1_metin).split())
            self.parcalar.append(" \u2063H1SONU\u2063 ")

    def handle_data(self, data):
        if self._yer:
            tag, tur = self._yer[-1]
            if tag == "script" and "ld+json" in tur.lower():
                self.jsonld.append(data)
            return
        if self._h1_icinde:
            self._h1_metin.append(data)
        self.parcalar.append(data)

    def metin(self):
        return " ".join("".join(self.parcalar).split())


def sayi(s):
    """'1.389,00', '1389.00', '8,60', '14.180' gibi yazımları sayıya çevirir."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = re.sub(r"[^\d.,]", "", str(s))
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        bas, son = s.rsplit(",", 1)
        s = s.replace(",", ".") if len(son) <= 2 and s.count(",") == 1 else s.replace(",", "")
    elif "." in s:
        bas, son = s.rsplit(".", 1)
        if len(son) == 3 or s.count(".") > 1:
            s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def stok_kodu(deger):
    d = (deger or "").lower()
    if any(k in d for k in ("outofstock", "soldout", "discontinued", "tükendi", "tukendi", "stokta yok")):
        return "tükendi"
    if "limited" in d or "kritik" in d:
        return "az"
    if "instock" in d or "stokta" in d or "preorder" in d:
        return "stokta"
    return None


def jsonld_urun(parcalar):
    """JSON-LD içindeki Product kaydından (fiyat, para birimi, stok) çıkarır."""
    def dolas(o):
        if isinstance(o, list):
            for x in o:
                yield from dolas(x)
        elif isinstance(o, dict):
            yield o
            for k in ("@graph", "mainEntity", "itemListElement"):
                if k in o:
                    yield from dolas(o[k])
    for ham in parcalar:
        try:
            veri = json.loads(ham.strip().rstrip(";"))
        except Exception:
            continue
        for o in dolas(veri):
            tur = o.get("@type")
            turler = tur if isinstance(tur, list) else [tur]
            if not any(t in ("Product", "ProductGroup") for t in turler):
                continue
            teklif = o.get("offers")
            if isinstance(teklif, list):
                teklif = teklif[0] if teklif else None
            if isinstance(teklif, dict):
                if teklif.get("@type") == "AggregateOffer" and isinstance(teklif.get("offers"), list) and teklif["offers"]:
                    teklif = {**teklif, **teklif["offers"][0]}
                ozel = teklif.get("priceSpecification")
                if isinstance(ozel, list):
                    ozel = ozel[0] if ozel else None
                fiyat = sayi(teklif.get("price") or teklif.get("lowPrice")
                             or (ozel.get("price") if isinstance(ozel, dict) else None))
                if fiyat:
                    return fiyat, teklif.get("priceCurrency"), stok_kodu(str(teklif.get("availability", "")))
    return None


PB_DESEN = {
    "TRY": [r"(?:₺|TL|TRY)\s*([\d.]+(?:,\d{1,2})?)", r"([\d.]+(?:,\d{1,2})?)\s*(?:₺|TL\b|TRY\b)"],
    "USD": [r"(?:\$|USD)\s*([\d.,]+\d)", r"([\d.,]*\d)\s*(?:\$|USD\b)"],
}


def metinden_fiyat(metin, para_birimi):
    """Ürün başlığından sonra gelen ilk fiyatı bulur."""
    i = metin.find("\u2063H1SONU\u2063")
    bolge = metin[i:i + 4000] if i >= 0 else metin
    en_iyi = None
    for desen in PB_DESEN.get(para_birimi, PB_DESEN["TRY"]):
        m = re.search(desen, bolge)
        if m and sayi(m.group(1)) and (en_iyi is None or m.start() < en_iyi[0]):
            en_iyi = (m.start(), sayi(m.group(1)))
    return en_iyi[1] if en_iyi else None


def metinden_stok(metin):
    i = metin.find("\u2063H1SONU\u2063")
    bolge = (metin[i:i + 3000] if i >= 0 else metin[:6000]).lower()
    for ifade, kod in (("tükendi", "tükendi"), ("stokta yok", "tükendi"),
                       ("gelince haber ver", "tükendi"), ("stok bitti", "tükendi"),
                       ("kritik stok", "az"), ("son ürün", "az"), ("stokta", "stokta"),
                       ("sepete ekle", "stokta")):
        if ifade in bolge:
            return kod
    return None


# ---------- görsel ----------

def jsonld_gorseller(parcalar):
    """JSON-LD içindeki Product kaydının görsel adresleri."""
    def adresler(g):
        if isinstance(g, str):
            yield g
        elif isinstance(g, list):
            for x in g:
                yield from adresler(x)
        elif isinstance(g, dict):
            yield from adresler(g.get("contentUrl") or g.get("url"))

    def dolas(o):
        if isinstance(o, list):
            for x in o:
                yield from dolas(x)
        elif isinstance(o, dict):
            tur = o.get("@type")
            if any(t in ("Product", "ProductGroup") for t in (tur if isinstance(tur, list) else [tur])):
                yield from adresler(o.get("image"))
            for k in ("@graph", "mainEntity", "itemListElement"):
                yield from dolas(o.get(k))
    for ham in parcalar:
        try:
            yield from dolas(json.loads(ham.strip().rstrip(";")))
        except Exception:
            continue


def gorsel_calisiyor(adres):
    """Adres, başka bir siteden istendiğinde de gerçekten resim döndürüyor mu?"""
    istek = urllib.request.Request(adres, headers={
        "User-Agent": UA, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
    try:
        with urllib.request.urlopen(istek, timeout=20) as yanit:
            return (yanit.headers.get_content_type().startswith("image/")
                    and yanit.geturl().startswith("https://") and len(yanit.read(600)) > 500)
    except Exception:
        return False


def gorsel_adresi(ham, sayfa_url=""):
    """Ham adresi https'li tam adrese çevirir; uygun değilse None."""
    adres = html.unescape(str(ham or "")).strip()
    if not adres:
        return None
    adres = urllib.parse.urljoin(sayfa_url, adres)
    if adres.startswith("http://"):
        adres = "https://" + adres[7:]
    adres = urllib.parse.quote(adres, safe="%/:=&?~#+!$,;'@()*[]")
    try:
        parca = urllib.parse.urlsplit(adres)
    except ValueError:
        return None
    if parca.scheme != "https" or "." not in (parca.hostname or "") or parca.username or len(adres) > 1000:
        return None
    return adres


def gorsel_bul(a, sayfa_url, eldeki=None):
    """Ürün görselini bulur: önce ürün kaydı (JSON-LD), sonra sayfanın paylaşım görseli."""
    adaylar = []
    for ham in [*jsonld_gorseller(a.jsonld), a.meta.get("og:image:secure_url"), a.meta.get("og:image"),
                a.meta.get("twitter:image")]:
        adres = gorsel_adresi(ham, sayfa_url)
        if adres and adres not in adaylar and "logo" not in adres.lower():
            adaylar.append(adres)
    if eldeki and eldeki in adaylar:
        return eldeki
    return next((x for x in adaylar[:4] if gorsel_calisiyor(x)), None)


def urun_oku(urun):
    """Döndürür: (durum, fiyat, para_birimi, stok, not). Bulursa urun["gorsel"]i de doldurur."""
    url = urun.get("url")
    if not url:
        return "baglanti_yok", None, None, None, "Bağlantı yok"
    if urun.get("atla") or any(s in url for s in ATLANAN_SITELER):
        return "atlandi", None, None, None, "Bu site otomatik okumaya izin vermiyor"
    try:
        sayfa = indir(url)
    except urllib.error.HTTPError as hata:
        if hata.code in (404, 410):
            return "sayfa_yok", None, None, None, f"Sayfa kaldırılmış ({hata.code})"
        return "okunamadi", None, None, None, f"Mağaza {hata.code} hatası verdi"
    except Exception as hata:
        return "okunamadi", None, None, None, f"Sayfa açılamadı: {type(hata).__name__}"

    a = Ayiklayici()
    try:
        a.feed(sayfa)
    except Exception:
        pass
    beklenen = urun.get("para_birimi") or "TRY"
    if not urun.get("gorsel_elle"):  # elle verilmiş görsele dokunma
        gorsel = gorsel_bul(a, url, urun.get("gorsel"))
        if gorsel:
            urun["gorsel"] = gorsel

    sonuc = jsonld_urun(a.jsonld)
    if sonuc:
        fiyat, pb, stok = sonuc
        pb = (pb or beklenen).upper().replace("TL", "TRY")
        kaynak = "JSON-LD"
    else:
        fiyat = sayi(a.meta.get("product:price:amount") or a.meta.get("og:price:amount")
                     or a.meta.get("itemprop:price") or a.meta.get("price"))
        pb = (a.meta.get("product:price:currency") or a.meta.get("og:price:currency")
              or a.meta.get("pricecurrency") or beklenen).upper().replace("TL", "TRY")
        stok = stok_kodu(a.meta.get("product:availability") or a.meta.get("og:availability")
                         or a.meta.get("availability"))
        kaynak = "meta"
        if not fiyat:
            fiyat = metinden_fiyat(a.metin(), beklenen)
            pb = beklenen
            kaynak = "sayfa metni"
    if stok is None:
        stok = metinden_stok(a.metin())
    if not fiyat:
        return "okunamadi", None, None, stok, "Fiyat sayfada bulunamadı"
    if urun.get("kdv_ekle"):
        fiyat = round(fiyat * (1 + float(urun["kdv_ekle"]) / 100), 2)
    return "tamam", round(fiyat, 2), pb, stok, f"Fiyat {kaynak} üzerinden okundu"


# ---------- ana akış ----------

def tl(v):
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s[:-3] if s.endswith(",00") else s


def yaz(dosya, veri):
    with open(dosya, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    with open(DOSYA, encoding="utf-8") as f:
        veri = json.load(f)
    gun = bugun()
    kur = kur_al()
    if kur:
        veri["kur"] = kur
    usd_try = (veri.get("kur") or {}).get("usd_try")

    dusenler, gelenler, rapor = [], [], []
    for urun in veri.get("urunler", []):
        durum, fiyat, pb, stok, notu = urun_oku(urun)
        eski_fiyat = urun.get("fiyat")
        eski_pb = urun.get("para_birimi")
        eski_stok = urun.get("stok")
        urun["durum"] = durum
        urun["durum_notu"] = notu
        if durum == "tamam":
            urun["kontrol"] = gun
            urun["para_birimi"] = pb
            degisti = (eski_fiyat is not None and eski_pb == pb
                       and abs(fiyat - eski_fiyat) > eski_fiyat * ESIK)
            if degisti:
                urun["onceki_fiyat_tl"] = urun.get("fiyat_tl")
                urun["degisim"] = gun
                if fiyat < eski_fiyat:
                    dusenler.append((urun, eski_fiyat, fiyat, pb))
            urun["fiyat"] = fiyat
            if stok:
                if eski_stok == "tükendi" and stok in ("stokta", "az"):
                    gelenler.append(urun)
                urun["stok"] = stok
        if urun.get("fiyat") is not None:
            if urun.get("para_birimi") == "USD":
                urun["fiyat_tl"] = round(urun["fiyat"] * usd_try, 2) if usd_try else urun.get("fiyat_tl")
            else:
                urun["fiyat_tl"] = urun["fiyat"]
        rapor.append(f"| {urun.get('ad')} | {durum} | "
                     f"{'' if urun.get('fiyat') is None else (('$' + str(urun['fiyat'])) if urun.get('para_birimi') == 'USD' else tl(urun['fiyat']) + ' TL')} | "
                     f"{urun.get('stok') or ''} | {notu} |")
        time.sleep(1.5)

    veri["guncellendi"] = gun
    yaz(DOSYA, veri)

    ozet = ["| Ürün | Durum | Fiyat | Stok | Not |", "|---|---|---|---|---|", *rapor]
    if kur:
        ozet.insert(0, f"Kur: 1 $ = {tl(kur['usd_try'])} TL ({kur['kaynak']}, {kur['tarih']})\n")
    print("\n".join(ozet))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n".join(ozet) + "\n")

    if dusenler or gelenler:
        satirlar = []
        if dusenler:
            satirlar.append("## Fiyatı düşenler\n")
            for u, eski, yeni, pb in dusenler:
                if pb == "USD":
                    fark = f"${eski:.2f} → ${yeni:.2f}"
                else:
                    fark = f"{tl(eski)} TL → {tl(yeni)} TL"
                satirlar.append(f"- [{u['ad']}]({u['url']}): {fark}")
        if gelenler:
            satirlar.append("\n## Yeniden stokta\n")
            for u in gelenler:
                satirlar.append(f"- [{u['ad']}]({u['url']}): {tl(u['fiyat_tl'])} TL")
        with open(BILDIRIM, "w", encoding="utf-8") as f:
            f.write("\n".join(satirlar) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
