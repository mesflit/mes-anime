"""Altyazı: videodan çıkarma, dışarıdan ekleme, temizleme ve İngilizce -> Türkçe çeviri.

Her bölüm klasöründe altyazılar <dil>.vtt adıyla durur (tr.vtt, en.vtt).
"""
import json
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .ayar import calistir
from . import pgs
from .video import akislar

RESIM_KODEKLERI = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}
_CEVIRI_KILIT = threading.Lock()
_SON_ISTEK = 0.0

# ---------- VTT okuma / yazma / temizleme ----------

ZAMAN = re.compile(r"^((?:\d+:)?\d{2}:\d{2}[.,]\d{3})\s+-->\s+((?:\d+:)?\d{2}:\d{2}[.,]\d{3})")
CIZIM = re.compile(r"^\s*m\s+-?\d+(\.\d+)?\s+-?\d+(\.\d+)?(\s+[lbmnsc](\s+-?\d+(\.\d+)?)+)+\s*$", re.I)


def _sn(t):
    p = [float(x) for x in t.replace(",", ".").split(":")]
    while len(p) < 3:
        p.insert(0, 0.0)
    return p[0] * 3600 + p[1] * 60 + p[2]


def _zaman(sn):
    sn = max(0.0, sn)
    return f"{int(sn // 3600):02d}:{int(sn % 3600 // 60):02d}:{sn % 60:06.3f}"


def oku(metin: str) -> list:
    """VTT/SRT metnini [[başlangıç, bitiş, yazı], ...] listesine çevirir."""
    satirlar = []
    for blok in re.split(r"\n\s*\n", metin.replace("\r", "").strip()):
        b = blok.split("\n")
        for i, s in enumerate(b):
            m = ZAMAN.match(s.strip())
            if m:
                satirlar.append([_sn(m[1]), _sn(m[2]), "\n".join(b[i + 1:])])
                break
    return satirlar


def yaz(satirlar: list) -> str:
    parca = ["WEBVTT", ""]
    for b, s, t in satirlar:
        parca += [f"{_zaman(b)} --> {_zaman(s)}", t, ""]
    return "\n".join(parca)


def _temiz_yazi(t):
    t = re.sub(r"\{[^}]*\}", "", t)                       # fansub notları / ASS etiketleri
    t = re.sub(r"\\[Nn]", "\n", t).replace("\\h", " ")
    t = re.sub(r"</?(b|i|u|s|c[^>]*|font[^>]*)>", "", t)
    sat = [re.sub(r"[ \t]+", " ", x).strip() for x in t.split("\n")]
    return "\n".join(x for x in sat if x and not CIZIM.match(x))


def temizle(satirlar: list, en_kisa=0.25) -> list:
    """Fansub notlarını, vektör çizimlerini ve kare kare tekrarları temizler."""
    sonuc, son = [], {}
    for b, s, t in sorted(satirlar, key=lambda x: (x[0], x[1])):
        t = _temiz_yazi(t)
        if not t:
            continue
        duz = t.replace("\n", " ")
        onceki = son.get(duz)
        if onceki and b <= onceki[1] + 0.15:              # aynı yazının tekrarı -> birleştir
            onceki[1] = max(onceki[1], s)
            continue
        son[duz] = [b, s, t]
        sonuc.append(son[duz])
    return [x for x in sonuc if x[1] - x[0] >= en_kisa]


def dosyayi_temizle(vtt: Path) -> int:
    satirlar = temizle(oku(vtt.read_text(encoding="utf-8", errors="ignore")))
    vtt.write_text(yaz(satirlar), encoding="utf-8")
    return len(satirlar)

# ---------- videodan çıkarma / dışarıdan ekleme ----------


def ekle(kaynak: Path, hedef: Path):
    """Hazır altyazı dosyasını (.srt, .ass, .vtt) temiz VTT olarak hedefe yazar."""
    calistir(["ffmpeg", "-v", "error", "-y", "-i", kaynak, hedef], sessiz=True)
    dosyayi_temizle(hedef)


def _akis_sec(metin: list, diller: tuple[str, ...]) -> int | None:
    """Verilen dillerden ilk metin akışını seçer (CC/SDH olmayanı tercih eder)."""
    adaylar = [x for x in metin if x[1].get("tags", {}).get("language", "").lower() in diller]
    if not adaylar:
        return None
    normal = [x for x in adaylar if not re.search(r"\b(cc|sdh|signs|songs)\b", x[1].get("tags", {}).get("title", ""), re.I)]
    return (normal or adaylar)[0][0]


def _pgs_cikar(video: Path, akis_no: int, hedef: Path, tess_dil: str, sessiz: bool) -> bool:
    """Tek bir PGS akışını geçici .sup olarak çıkarır ve OCR ile hedef .vtt'ye yazar."""
    if not pgs.ocr_var_mi(tess_dil):
        return False
    with tempfile.TemporaryDirectory() as tmp:
        sup = Path(tmp) / "sub.sup"
        calistir(["ffmpeg", "-v", "error", "-y", "-i", video, "-map", f"0:s:{akis_no}", "-c", "copy", sup], sessiz=True)
        satirlar = temizle(pgs.sup_ocr(sup, dil=tess_dil))
    if not satirlar:
        return False
    hedef.write_text(yaz(satirlar), encoding="utf-8")
    if not sessiz:
        print(f"📝 {hedef.name} (PGS OCR): {len(satirlar)} satır")
    return True


def cikar(video: Path, klasor: Path, sessiz: bool = False) -> str | None:
    """Videodaki altyazıları (metin veya PGS OCR ile tr.vtt / en.vtt) çıkarır.

    Döndürür: çıkarılan öncelikli dil ("tr" veya "en") veya None.
    Resim altyazı OCR edilemezse .sup olarak videonun yanına kaydeder.
    """
    liste = akislar(video, "s")
    if not liste:
        if not sessiz:
            print("⚠️  Videoda gömülü altyazı yok.")
        return None
    metin = [(i, s) for i, s in enumerate(liste) if s.get("codec_name") not in RESIM_KODEKLERI]
    if not metin:
        pgs_liste = [(i, s) for i, s in enumerate(liste) if s.get("codec_name") == "hdmv_pgs_subtitle"]
        cikan = []
        secilen_idx = 0
        if pgs_liste:
            tr_i = _akis_sec(pgs_liste, ("tur", "tr"))
            en_i = _akis_sec(pgs_liste, ("eng", "en"))
            if tr_i is None and en_i is None:
                normal = [x for x in pgs_liste if not re.search(r"\b(cc|sdh|signs|songs)\b", x[1].get("tags", {}).get("title", ""), re.I)]
                en_i = (normal or pgs_liste)[0][0]
            secilen_idx = tr_i if tr_i is not None else (en_i if en_i is not None else pgs_liste[0][0])
            if tr_i is not None and not (klasor / "tr.vtt").exists():
                if _pgs_cikar(video, tr_i, klasor / "tr.vtt", "tur", sessiz):
                    cikan.append("tr")
            if en_i is not None and not (klasor / "en.vtt").exists():
                if _pgs_cikar(video, en_i, klasor / "en.vtt", "eng", sessiz):
                    cikan.append("en")
            if cikan:
                return cikan[0]
        sup = video.with_suffix(".sup")
        calistir(["ffmpeg", "-v", "error", "-y", "-i", video, "-map", f"0:s:{secilen_idx}", "-c", "copy", sup], sessiz=True)
        print(f"⚠️  Altyazı resim formatında, metne çevrilemedi. OCR için kaydedildi: {sup}")
        print("    Otomatik OCR için tesseract + tesseract-data-eng kur, ya da .srt ile: --altyazi tr:dosya.srt")
        return None

    cikan = []
    tr_i = _akis_sec(metin, ("tur", "tr"))
    if tr_i is not None and not (klasor / "tr.vtt").exists():
        hedef = klasor / "tr.vtt"
        calistir(["ffmpeg", "-v", "error", "-y", "-i", video, "-map", f"0:s:{tr_i}", hedef], sessiz=True)
        n = dosyayi_temizle(hedef)
        if not sessiz:
            print(f"📝 tr.vtt (gömülü): {n} satır")
        cikan.append("tr")

    en_i = _akis_sec(metin, ("eng", "en"))
    if en_i is None and not cikan:
        en_i = metin[0][0]
    if en_i is not None and not (klasor / "en.vtt").exists():
        hedef = klasor / "en.vtt"
        calistir(["ffmpeg", "-v", "error", "-y", "-i", video, "-map", f"0:s:{en_i}", hedef], sessiz=True)
        n = dosyayi_temizle(hedef)
        if not sessiz:
            print(f"📝 en.vtt: {n} satır")
        cikan.append("en")

    return cikan[0] if cikan else None

# ---------- çeviri (harici paket gerektirmez) ----------


def ceviri_var_mi() -> bool:
    """Standart kütüphane ile Google Translate gtx uç noktası her zaman hazır."""
    return True


def _gtx_cevir(metin: str, kaynak: str = "en", hedef: str = "tr") -> str:
    """translate.googleapis.com gtx uç noktası (POST, standart kütüphane)."""
    global _SON_ISTEK
    with _CEVIRI_KILIT:                                     # paralel işlerde hız sınırını koru
        bekle = 1.2 - (time.monotonic() - _SON_ISTEK)
        if bekle > 0:
            time.sleep(bekle)
        veri = urllib.parse.urlencode({
            "client": "gtx", "sl": kaynak, "tl": hedef, "dt": "t", "q": metin,
        }).encode("utf-8")
        istek = urllib.request.Request(
            "https://translate.googleapis.com/translate_a/single",
            data=veri,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            },
        )
        with urllib.request.urlopen(istek, timeout=20) as r:
            yanit = json.loads(r.read().decode("utf-8"))
        _SON_ISTEK = time.monotonic()
    if not yanit or not yanit[0]:
        raise RuntimeError("boş çeviri yanıtı")
    return "".join(parca[0] for parca in yanit[0] if parca and parca[0])


def _toplu_cevir(yazilar: list[str]) -> list[str]:
    """Satırları numaralayıp tek istekte çevirir (hız + bağlam)."""
    giden = "\n".join(f"[{i}] {t.replace(chr(10), ' / ')}" for i, t in enumerate(yazilar))
    gelen = {}
    for s in (_gtx_cevir(giden) or "").split("\n"):
        m = re.match(r"\s*\[(\d+)\]\s*(.*)", s)
        if m:
            gelen[int(m[1])] = m[2].strip().replace(" / ", "\n")
    sonuc = []
    for i, t in enumerate(yazilar):
        if i in gelen and gelen[i]:
            sonuc.append(gelen[i])
        else:
            sonuc.append(_gtx_cevir(t.replace("\n", " / ")).replace(" / ", "\n") or t)
    return sonuc


def cevir(en_vtt: Path, tr_vtt: Path, sessiz: bool = False):
    """en.vtt -> tr.vtt makine çevirisi (harici paket gerekmez)."""
    satirlar = temizle(oku(en_vtt.read_text(encoding="utf-8")))
    essiz = list(dict.fromkeys(t for _, _, t in satirlar))
    karsilik = {}
    for i in range(0, len(essiz), 40):
        grup = essiz[i:i + 40]
        for deneme in range(4):
            try:
                karsilik.update(zip(grup, _toplu_cevir(grup)))
                break
            except Exception as e:
                if deneme == 3:
                    raise RuntimeError(f"çeviri başarısız ({type(e).__name__}: {e})") from e
                if not sessiz:
                    print(f"  tekrar deneniyor ({type(e).__name__})")
                time.sleep(3 * (deneme + 1))
        if not sessiz:
            print(f"  🇹🇷 çeviri {min(i + 40, len(essiz))}/{len(essiz)}")
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".vtt", encoding="utf-8") as f:
        f.write(yaz([[b, s, karsilik.get(t, t)] for b, s, t in satirlar]))
    shutil.move(f.name, tr_vtt)


def hazirla(video: Path, klasor: Path, harici: list[str] | None = None, turkce: bool = True, sessiz: bool = False):
    """Bir bölümün altyazılarını hazırlar:
    1) --altyazi dil:dosya ile verilenler, 2) videodan gömülü TR/EN, 3) TR yoksa EN -> TR çeviri.
    """
    for h in harici or []:
        dil, yol = h.split(":", 1) if ":" in h else ("tr", h)
        ekle(Path(yol), klasor / f"{dil}.vtt")
        if not sessiz:
            print(f"📝 {dil}.vtt eklendi ({yol})")
    if not (klasor / "en.vtt").exists() or not (klasor / "tr.vtt").exists():
        cikar(video, klasor, sessiz=sessiz)
    if turkce and not (klasor / "tr.vtt").exists() and (klasor / "en.vtt").exists():
        try:
            cevir(klasor / "en.vtt", klasor / "tr.vtt", sessiz=sessiz)
        except RuntimeError as e:
            print(f"⚠️  Türkçe altyazı yapılamadı: {e}. Sonra: python3 mes.py altyazi cevir <depo>")
