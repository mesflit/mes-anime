"""Sitenin günlük şifresi.

Site statik (GitHub Pages) olduğu için şifreyi kontrol edecek bir sunucu yok. Bu yüzden şifre
"kontrol edilmez", anahtar olarak kullanılır: video anahtarı (VIDEO_SECRET_KEY) sayfaya açık
yazılmaz, günün şifresiyle kilitlenmiş hali yazılır. Doğru şifreyi bilmeyen anahtarı çözemez,
dolayısıyla videoları da çözemez.

    ana anahtar (SITE_SIFRE_ANAHTARI)  -- sadece GitHub secret'ında ve sahibinin cihazında
      │
      ├─ günün şifresi = HMAC-SHA256(ana, "mes-anime/sifre/v1/<gün>")  -> 16 karakter (~78 bit)
      ├─ günün tuzu    = HMAC-SHA256(ana, "mes-anime/tuz/v1/<gün>")[:16]
      │
      └─ kilit anahtarı = PBKDF2-SHA256(şifre, tuz, 600.000 tur) -> AES-256-GCM
                          AES-GCM(VIDEO_SECRET_KEY, ek veri = "mes-anime/kilit/v1/<gün>")

<gün> Türkiye tarihidir (UTC+3, YYYY-AA-GG). Yayın bugünün ve yarının kaydını sayfaya yazar;
gece yayını gecikirse de yeni gün açılabilir. Tarayıcı tarafı: assets/js/sifre.js.
Bu dosyadaki sabitleri ve türetmeyi değiştirirsen sifre.js ve Android uygulaması da değişmeli.

Komut satırı (deploy.yml kullanır):
    VIDEO_SECRET_KEY=... SITE_SIFRE_ANAHTARI=... python3 -m araclar.kilit yayin _site/index.html
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import sys

ALFABE = "ABCDEFGHJKMNPQRSTVWXYZ23456789"   # karışan harfler yok (I L O U 0 1)
SIFRE_UZUNLUGU = 16                        # 30^16 ≈ 2^78
TUR = 600_000                              # PBKDF2-SHA256 (OWASP 2023 önerisi)
SURUM = 1
YER_TUTUCU = "__SITE_KILIDI__"
TR_SAAT_FARKI = dt.timedelta(hours=3)      # Türkiye 2016'dan beri sürekli UTC+3


def bugun(gun_farki: int = 0) -> str:
    """Türkiye tarihine göre YYYY-AA-GG."""
    simdi = dt.datetime.now(dt.timezone.utc) + TR_SAAT_FARKI + dt.timedelta(days=gun_farki)
    return simdi.strftime("%Y-%m-%d")


def _ana_bayt(ana: str) -> bytes:
    ana = ana.strip()
    if len(ana) < 32:
        raise ValueError("SITE_SIFRE_ANAHTARI çok kısa (en az 32 karakter olmalı)")
    return ana.encode("utf-8")


def _hmac(ana: str, etiket: str) -> bytes:
    return hmac.new(_ana_bayt(ana), etiket.encode("utf-8"), hashlib.sha256).digest()


def gunluk_sifre(ana: str, gun: str) -> str:
    """Günün şifresi, okunaklı biçimde: ABCD-EFGH-JKMN-PQRS"""
    karakterler, sayac = [], 0
    while len(karakterler) < SIFRE_UZUNLUGU:
        for b in _hmac(ana, f"mes-anime/sifre/v{SURUM}/{gun}/{sayac}"):
            if b < 240:                     # 240 = 30*8: eşit dağılım için reddederek örnekleme
                karakterler.append(ALFABE[b % 30])
                if len(karakterler) == SIFRE_UZUNLUGU:
                    break
        sayac += 1
    s = "".join(karakterler)
    return "-".join(s[i:i + 4] for i in range(0, SIFRE_UZUNLUGU, 4))


def normallestir(sifre: str) -> str:
    """Kullanıcının yazdığını şifreye çevirir: büyük harf, boşluk/tire yok. sifre.js ile aynı."""
    return re.sub(r"[\s\-]", "", sifre).upper()


def gunluk_tuz(ana: str, gun: str) -> bytes:
    return _hmac(ana, f"mes-anime/tuz/v{SURUM}/{gun}")[:16]


def _kilit_anahtari(sifre: str, tuz: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", normallestir(sifre).encode("utf-8"), tuz, TUR, 32)


def _ek_veri(gun: str) -> bytes:
    return f"mes-anime/kilit/v{SURUM}/{gun}".encode("utf-8")


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def parmak_izi(video_anahtari: str) -> str:
    """Anahtarın herkese açık parmak izi: cihazdaki anahtar sitedekiyle aynı mı diye bakmak için.

    Video anahtarı SHA-256(gizli)[:16]'dır; parmak izi ayrı etiketle hesaplanır, anahtar hakkında bilgi vermez.
    """
    return hashlib.sha256(("mes-anime/parmak-izi/v1/" + video_anahtari.strip()).encode("utf-8")).hexdigest()[:16]


def kilitle(video_anahtari: str, ana: str, gunler: list[str]) -> dict:
    """Video anahtarını verilen günlerin şifreleriyle kilitler (sayfaya yazılacak veri)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not video_anahtari.strip():
        raise ValueError("VIDEO_SECRET_KEY boş")
    kayitlar = []
    for gun in gunler:
        tuz = gunluk_tuz(ana, gun)
        iv = secrets.token_bytes(12)
        veri = AESGCM(_kilit_anahtari(gunluk_sifre(ana, gun), tuz)).encrypt(
            iv, video_anahtari.strip().encode("utf-8"), _ek_veri(gun))
        kayitlar.append({"gun": gun, "tuz": _b64(tuz), "iv": _b64(iv), "veri": _b64(veri)})
    return {"v": SURUM, "tur": TUR, "pi": parmak_izi(video_anahtari), "kayitlar": kayitlar}


def coz(kilit: dict, sifre: str) -> str | None:
    """Sayfadaki kilidi şifreyle açar; olmazsa None. (mes.py anahtar kullanır)"""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    for k in kilit.get("kayitlar", []):
        tuz = base64.b64decode(k["tuz"])
        try:
            duz = AESGCM(hashlib.pbkdf2_hmac("sha256", normallestir(sifre).encode("utf-8"), tuz,
                                             int(kilit["tur"]), 32)).decrypt(
                base64.b64decode(k["iv"]), base64.b64decode(k["veri"]), _ek_veri(k["gun"]))
            return duz.decode("utf-8")
        except InvalidTag:
            continue
    return None


def sayfadan_kilit(sayfa: str) -> dict | None:
    """index.html içindeki <script id="kilit" type="application/json"> verisi."""
    m = re.search(r'<script id="kilit" type="application/json">\s*(.*?)\s*</script>', sayfa, re.S)
    if not m or m[1] == YER_TUTUCU:
        return None
    try:
        return json.loads(m[1])
    except ValueError:
        return None


def yayin(dosya: str):
    """deploy.yml: index.html'deki yer tutucuyu bugünün ve yarının kilidiyle değiştirir.

    Bir şey eksikse hata verip durur: şifresiz/korumasız bir site asla yayınlanmaz.
    """
    video = os.environ.get("VIDEO_SECRET_KEY", "").strip()
    ana = os.environ.get("SITE_SIFRE_ANAHTARI", "").strip()
    if not video:
        sys.exit("::error::VIDEO_SECRET_KEY secret'ı yok. Site yayınlanmadı.")
    if not ana:
        sys.exit("::error::SITE_SIFRE_ANAHTARI secret'ı yok (python3 mes.py kilit-kur). Site yayınlanmadı.")
    with open(dosya, encoding="utf-8") as f:
        sayfa = f.read()
    if sayfa.count(YER_TUTUCU) != 1:
        sys.exit(f"::error::{dosya} içinde {YER_TUTUCU} tam bir kez olmalı. Site yayınlanmadı.")
    gunler = [bugun(0), bugun(1)]
    veri = json.dumps(kilitle(video, ana, gunler), separators=(",", ":"))
    with open(dosya, "w", encoding="utf-8") as f:
        f.write(sayfa.replace(YER_TUTUCU, veri))
    print(f"🔒 Kilit yazıldı: {', '.join(gunler)} (Türkiye tarihi)")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "yayin":
        yayin(sys.argv[2])
    else:
        sys.exit("kullanım: python3 -m araclar.kilit yayin <index.html>")
