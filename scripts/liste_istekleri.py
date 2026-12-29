#!/usr/bin/env python3
"""Sayfadaki "Ürün ekle" ve "Listeden çıkar" tuşlarının isteklerini uygular.

Tuşlar, içi doldurulmuş bir GitHub issue'su açar. Bu betik yalnızca depo sahibinin
açtığı, hâlâ açık olan istekleri okur ve items.json'u ona göre değiştirir. Çıkarılan
ürün silinmez, cikarilanlar.json'a taşınır; oradan geri alınabilir.

  liste_istekleri.py uygula   istekleri uygular, cevapları SONUC dosyasına yazar
  liste_istekleri.py bildir   cevapları issue'lara yazıp kapatır (kayıt gönderildikten sonra)

Issue metni güvenilmez veri sayılır: hiçbir alanı kabuğa verilmez, hepsi denetlenir.
Yalnızca Python'un kendi kütüphanelerini kullanır.
"""
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fiyat_kontrol as fk  # noqa: E402

CIKANLAR = os.path.join(fk.KOK, "cikarilanlar.json")
SONUC = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "liste_sonuc.json")
API = "https://api.github.com"
SAYFA = "https://aterist.github.io/istek-listesi/#duzenle"


class Hatali(Exception):
    """İstek uygulanamadı; mesajı issue'ya cevap olarak yazılır."""


# ---------- GitHub ----------

def github(yol, veri=None, yontem=None):
    istek = urllib.request.Request(
        API + yol, method=yontem or ("POST" if veri is not None else "GET"),
        data=None if veri is None else json.dumps(veri).encode(),
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "istek-listesi"})
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        return json.loads(yanit.read() or b"null")


def istekleri_getir(depo, sahip, issue_no=None):
    """Sahibinin açık istekleri, eskiden yeniye. Yeni açılan issue listeye geç düşebildiği için ayrıca okunur."""
    bulunan = github(f"/repos/{depo}/issues?state=open&per_page=100&sort=created&direction=asc"
                     f"&creator={urllib.parse.quote(sahip)}")
    if issue_no and all(x["number"] != int(issue_no) for x in bulunan):
        bulunan.append(github(f"/repos/{depo}/issues/{int(issue_no)}"))
    return [x for x in bulunan if istek_mi(x, sahip)]


def istek_mi(issue, sahip):
    return (issue.get("state") == "open" and "pull_request" not in issue
            and (issue.get("user") or {}).get("login") == sahip
            and issue.get("author_association") == "OWNER"
            and '"liste"' in (issue.get("body") or ""))


# ---------- istek metni ----------

def coz(govde):
    govde, istek = govde or "", None
    for m in re.finditer(r"\{", govde):
        try:
            aday, _ = json.JSONDecoder().raw_decode(govde, m.start())
        except ValueError:
            continue
        if "liste" in aday:
            istek = aday
            break
    if istek is None:
        raise Hatali("İstek metni bozulmuş, okuyamadım. Sayfadaki tuşla yeniden dener misin?")
    if istek.get("liste") not in ("ekle", "cikar", "geri_al"):
        raise Hatali("Ne yapacağımı anlayamadım. Sayfadaki tuşla yeniden dener misin?")
    return istek


def yazi(istek, alan, en_cok):
    v = istek.get(alan)
    if not isinstance(v, str):
        return ""
    v = "".join(" " if unicodedata.category(h) in ("Cc", "Zl", "Zp") else h for h in v
                if unicodedata.category(h) != "Cf")
    return " ".join(v.split())[:en_cok].strip()


def baglanti(istek, alan="url"):
    ham = istek.get(alan)
    if not isinstance(ham, str) or not ham.strip():
        return None
    ham = ham.strip()
    try:
        p = urllib.parse.urlsplit(ham)
        uygun = (p.scheme in ("http", "https") and p.username is None and p.port is None
                 and re.fullmatch(r"[\w-]+(\.[\w-]+)+", p.hostname or "") and not re.search(r'[\s<>"\\]', ham)
                 and not re.fullmatch(r"[\d.]+", p.hostname) and len(ham) <= 1500)
    except ValueError:
        uygun = False
    if not uygun:
        raise Hatali("Bağlantı geçerli bir web adresi değil. https:// ile başlayan ürün adresini yapıştırıp yeniden dene.")
    return ham


def kod(metin):
    """Cevapta ürün adını düz metin olarak gösterir (etiketleme ya da bağlantı oluşmaz)."""
    return "`" + str(metin).replace("`", "'") + "`"


def kimlik(ad, dolu):
    duz = unicodedata.normalize("NFKD", ad.lower().replace("ı", "i")).encode("ascii", "ignore").decode()
    kok = re.sub(r"[^a-z0-9]+", "-", duz).strip("-")[:40].strip("-") or "urun"
    aday, n = kok, 2
    while aday in dolu:
        aday, n = f"{kok}-{n}", n + 1
    return aday


def site(url):
    return re.sub(r"^www\.", "", urllib.parse.urlsplit(url).hostname or "")


def adres_ozu(url):
    p = urllib.parse.urlsplit(url)
    return site(url), p.path.rstrip("/")


# ---------- işlemler ----------

def ekle(istek, veri, cikan, no):
    urunler = veri["urunler"]
    if any(x.get("istek") == no for x in urunler + cikan["urunler"]):
        return "Bu ürün listeye zaten eklenmişti."
    ad, kategori = yazi(istek, "ad", 120), yazi(istek, "kategori", 40)
    url = baglanti(istek)
    if not ad:
        raise Hatali("Ürünün adı boş. Sayfadaki tuşla yeniden dener misin?")
    if not url:
        raise Hatali("Ürünün bağlantısı boş. Sayfadaki tuşla yeniden dener misin?")
    if not kategori or kategori.lower() in ("tümü", "tumu"):
        kategori = "Diğer"
    kategori = next((x["kategori"] for x in urunler
                     if x.get("kategori", "").casefold() == kategori.casefold()), kategori)
    ayni = next((x for x in urunler if x.get("url") and x["ad"].casefold() == ad.casefold()
                 and adres_ozu(x["url"]) == adres_ozu(url)), None)
    if ayni:
        return f"{kod(ayni['ad'])} zaten listede, ikinci kez eklemedim."

    elle = None
    if yazi(istek, "fiyat", 30):
        elle = fk.sayi(yazi(istek, "fiyat", 30))
        if not elle or not 0 < elle < 1e8:
            raise Hatali("Fiyatı okuyamadım. Yalnız sayı yazıp (örneğin 1.299,90) yeniden dener misin?")
    pb = "USD" if istek.get("para_birimi") == "USD" else "TRY"
    kardes = [x for x in urunler if x.get("url") and site(x["url"]) == site(url)]

    urun = {
        "id": kimlik(ad, {x["id"] for x in urunler + cikan["urunler"]}),
        "ad": ad, "kategori": kategori, "aciklama": yazi(istek, "aciklama", 300),
        "magaza": kardes[0].get("magaza") if kardes else site(url),
        "url": url, "para_birimi": pb, "fiyat": None, "fiyat_tl": None,
        "onceki_fiyat_tl": None, "eski_fiyat_tl": None, "stok": None, "durum": None,
        "durum_notu": None, "kontrol": None, "degisim": None, "istek": no,
    }
    gorsel = baglanti(istek, "gorsel")
    if gorsel:
        gorsel = fk.gorsel_adresi(gorsel)
        if gorsel:
            urun["gorsel"], urun["gorsel_elle"] = gorsel, True
    # Aynı mağazanın çoğu ürününde KDV ekleniyorsa (sitede KDV hariç yazıyorsa) burada da ekle
    kdvler = [x.get("kdv_ekle") for x in kardes]
    if kdvler and kdvler[0] and all(k == kdvler[0] for k in kdvler):
        urun["kdv_ekle"] = kdvler[0]

    durum, fiyat, okunan_pb, stok, notu = fk.urun_oku(urun)
    notlar = []
    if durum == "tamam" and elle and okunan_pb == pb and abs(fiyat - elle) > elle * 0.02:
        if not urun.get("kdv_ekle") and abs(fiyat * 1.2 - elle) <= elle * 0.02:
            urun["kdv_ekle"], fiyat = 20, round(fiyat * 1.2, 2)
            notlar.append("Mağaza sayfası KDV hariç fiyat veriyor, KDV'yi ben ekliyorum.")
        elif not 0.6 < fiyat / elle < 1.6:
            durum, urun["atla"] = "okunamadi", True
            notu = "Sayfadan okunan fiyat elle yazılandan çok farklı"
            notlar.append("Sayfadan okuduğum fiyat yazdığından çok farklıydı, o yüzden senin yazdığını kullandım. "
                          "Bu ürünün fiyatı kendiliğinden güncellenmeyecek.")
    urun["durum"], urun["durum_notu"] = durum, notu
    if stok:
        urun["stok"] = stok
    if durum == "tamam":
        urun["fiyat"], urun["para_birimi"] = fiyat, okunan_pb
    elif elle:
        urun["fiyat"] = elle
    if urun["fiyat"] is not None:
        urun["kontrol"] = fk.bugun()
        if urun["para_birimi"] == "USD":
            kur = fk.kur_al() or veri.get("kur") or {}
            if kur.get("usd_try"):
                urun["fiyat_tl"] = round(urun["fiyat"] * kur["usd_try"], 2)
        elif urun["para_birimi"] == "TRY":
            urun["fiyat_tl"] = urun["fiyat"]
        urun["eski_fiyat_tl"] = urun["fiyat_tl"]
    urunler.append(urun)

    if durum == "tamam" and urun["fiyat_tl"]:
        notlar.insert(0, f"Mağazadan okunan fiyat: {fk.tl(urun['fiyat_tl'])} TL.")
    elif durum == "sayfa_yok":
        notlar.insert(0, "Bağlantıdaki sayfa açılmıyor (mağaza \"yok\" diyor). Adresi kontrol etmende fayda var.")
    elif elle and not urun.get("atla"):
        notlar.insert(0, "Bu mağazanın fiyatı kendiliğinden okunamadı, yazdığın fiyat görünüyor.")
    elif not elle:
        notlar.insert(0, "Bu mağazanın fiyatı kendiliğinden okunamadı, kartta fiyat yok. "
                         "Fiyat görünsün istersen ürünü çıkarıp fiyatı elle yazarak yeniden ekle.")
    if not urun.get("gorsel"):
        notlar.append("Ürünün görselini de bulamadım, kart görselsiz.")
    return " ".join([f"{kod(ad)} listeye eklendi.", *notlar])


def cikar(istek, veri, cikan, no):
    kim = yazi(istek, "id", 80)
    i = next((i for i, x in enumerate(veri["urunler"]) if x["id"] == kim), None)
    if i is None:
        eski = next((x for x in cikan["urunler"] if x["id"] == kim), None)
        if eski:
            return f"{kod(eski['ad'])} zaten çıkarılmış."
        raise Hatali("Bu ürünü listede bulamadım. Sayfayı yenileyip yeniden dener misin?")
    urun = veri["urunler"].pop(i)
    cikan["urunler"].insert(0, {**urun, "cikarildi": fk.bugun(), "sira": i})
    return (f"{kod(urun['ad'])} listeden çıkarıldı. Fikrini değiştirirsen sayfadaki "
            "\"Çıkarılanlar\" tuşundan geri alabilirsin.")


def geri_al(istek, veri, cikan, no):
    kim = yazi(istek, "id", 80)
    i = next((i for i, x in enumerate(cikan["urunler"]) if x["id"] == kim), None)
    if i is None:
        zaten = next((x for x in veri["urunler"] if x["id"] == kim), None)
        if zaten:
            return f"{kod(zaten['ad'])} zaten listede."
        raise Hatali("Bu ürünü çıkarılanlar arasında bulamadım. Sayfayı yenileyip yeniden dener misin?")
    urun = cikan["urunler"].pop(i)
    urun.pop("cikarildi", None)
    sira = urun.pop("sira", None)
    veri["urunler"].insert(len(veri["urunler"]) if sira is None else sira, urun)
    return f"{kod(urun['ad'])} listeye geri geldi."


ISLEM = {"ekle": ekle, "cikar": cikar, "geri_al": geri_al}


def uygula(issueler, veri, cikan):
    sonuc = []
    for issue in issueler:
        no = issue["number"]
        try:
            istek = coz(issue.get("body"))
            cevap, oldu = ISLEM[istek["liste"]](istek, veri, cikan, no), True
        except Hatali as hata:
            cevap, oldu = str(hata), False
        except Exception as hata:  # tek bir bozuk istek günlük kontrolü durdurmasın
            print(f"#{no}: {type(hata).__name__}: {hata}")
            cevap, oldu = "Beklenmedik bir hata oldu, bu isteği uygulayamadım.", False
        sonuc.append({"no": no, "cevap": cevap, "oldu": oldu})
        print(f"#{no}: {'uygulandı' if oldu else 'uygulanamadı'}")
    return sonuc


def main():
    depo = os.environ["GITHUB_REPOSITORY"]
    if sys.argv[1:] == ["bildir"]:
        if not os.path.exists(SONUC):
            return 0
        with open(SONUC, encoding="utf-8") as f:
            sonuc = json.load(f)
        for s in sonuc:
            ek = f"\n\n[Listeyi aç]({SAYFA}) (sayfanın yenilenmesi bir iki dakika sürebilir)"
            github(f"/repos/{depo}/issues/{s['no']}/comments", {"body": s["cevap"] + ek})
            github(f"/repos/{depo}/issues/{s['no']}",
                   {"state": "closed", "state_reason": "completed" if s["oldu"] else "not_planned"}, "PATCH")
        return 0

    issueler = istekleri_getir(depo, os.environ["GITHUB_REPOSITORY_OWNER"], os.environ.get("ISSUE_NO"))
    if not issueler:
        print("Bekleyen istek yok.")
        return 0
    with open(fk.DOSYA, encoding="utf-8") as f:
        veri = json.load(f)
    with open(CIKANLAR, encoding="utf-8") as f:
        cikan = json.load(f)
    sonuc = uygula(issueler, veri, cikan)
    fk.yaz(fk.DOSYA, veri)
    fk.yaz(CIKANLAR, cikan)
    fk.yaz(SONUC, sonuc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
