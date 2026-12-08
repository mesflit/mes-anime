"""Ortak ayarlar ve yardımcılar."""
import os
import subprocess
import sys
from pathlib import Path

KULLANICI = os.environ.get("GH_USER", "mesflit")        # GitHub kullanıcı adı
KOK = Path(__file__).resolve().parent.parent              # mes-anime klasörü
DEPOLAR_TXT = KOK / "data" / "depolar.txt"
DILLER = {"tr": "Türkçe", "en": "İngilizce", "jp": "Japonca", "ja": "Japonca"}
VIDEO_UZANTILARI = {".mkv", ".mp4", ".avi", ".webm", ".mov", ".m4v"}
SITE = os.environ.get("MES_SITE", f"https://{KULLANICI}.github.io/mes-anime/")   # yayındaki site
ANAHTAR_DOSYASI = Path.home() / ".mes-anime-anahtar"     # video anahtarının bu cihazdaki kopyası
ANA_ANAHTAR_DOSYASI = Path.home() / ".mes-anime-sifre"   # günlük şifrelerin ana anahtarı


def depo_yolu(depo: str) -> Path:
    """Video deposu mes-anime'nin yanında durur: ../<depo>"""
    return KOK.parent / depo


def calistir(komut, sessiz=False, **kw):
    """Komutu çalıştırır, hata olursa durur."""
    if not sessiz:
        print("▶", " ".join(str(k) for k in komut))
    return subprocess.run([str(k) for k in komut], check=True, **kw)


def cikti(komut) -> str:
    """Komutun çıktısını döndürür (hata olursa boş)."""
    r = subprocess.run([str(k) for k in komut], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def hata(mesaj: str):
    sys.exit(f"❌ {mesaj}")


def sitenin_sayfasi() -> str:
    import urllib.request
    try:
        with urllib.request.urlopen(SITE, timeout=30) as r:
            return r.read().decode("utf-8", "ignore")
    except Exception as e:
        hata(f"Site okunamadı ({SITE}): {e}\n   Site başka adresteyse: MES_SITE=https://adres/ python3 mes.py anahtar")


def ana_anahtar(zorunlu: bool = True) -> str:
    """Günlük şifrelerin ana anahtarı: SITE_SIFRE_ANAHTARI ortam değişkeni -> ~/.mes-anime-sifre"""
    ana = os.environ.get("SITE_SIFRE_ANAHTARI", "").strip()
    if not ana and ANA_ANAHTAR_DOSYASI.exists():
        ana = ANA_ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip()
    if not ana and zorunlu:
        hata(f"Ana anahtar bu cihazda yok ({ANA_ANAHTAR_DOSYASI}).\n"
             "   İlk kurulum: python3 mes.py kilit-kur\n"
             "   Başka cihazda kuruluysa oradaki dosyayı bu cihaza güvenli bir yolla kopyala.")
    return ana


def anahtari_siteden_al() -> str:
    """Yayındaki siteden video anahtarını alır.

    Site artık anahtarı açık yazmaz, günün şifresiyle kilitler (araclar/kilit.py). Kilit, bu
    cihazdaki ana anahtardan hesaplanan günün şifresiyle açılır.
    """
    import re
    from . import kilit
    sayfa = sitenin_sayfasi()
    m = re.search(r'const SECRET_KEY = "([^"]*)"', sayfa)      # eski biçim (kilitten önceki site)
    if m and m[1] and m[1] != "__VIDEO_SECRET_KEY__":
        return m[1]
    k = kilit.sayfadan_kilit(sayfa)
    if not k:
        hata(f"{SITE} içinde kilit bulunamadı. Adres doğru mu? (MES_SITE ile değiştirilebilir)")
    ana = ana_anahtar()
    try:
        for kayit in k["kayitlar"]:
            anahtar = kilit.coz({**k, "kayitlar": [kayit]}, kilit.gunluk_sifre(ana, kayit["gun"]))
            if anahtar:
                return anahtar
    except ImportError:
        hata("Kilidi açmak için 'cryptography' gerekli. Termux: pkg install python-cryptography\n"
             "   Diğer: python3 -m pip install cryptography")
    hata("Sitedeki kilit bu cihazdaki ana anahtarla açılmadı (ana anahtar farklı ya da gece yayını çalışmamış).")


def gizli_dosya_yaz(yol: Path, deger: str):
    """Sadece bu kullanıcının okuyabileceği dosya (0600), içerik yazılmadan önce izin verilir."""
    fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(deger + "\n")
    try:
        yol.chmod(0o600)
    except OSError:
        pass


def anahtari_kaydet(anahtar: str):
    gizli_dosya_yaz(ANAHTAR_DOSYASI, anahtar)


def gizli_anahtar() -> str:
    """Sırayla: VIDEO_SECRET_KEY ortam değişkeni -> ~/.mes-anime-anahtar -> siteden al ve kaydet."""
    anahtar = os.environ.get("VIDEO_SECRET_KEY", "").strip()
    if not anahtar and ANAHTAR_DOSYASI.exists():
        anahtar = ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip()
    if not anahtar:
        print(f"🔑 Anahtar bu cihazda yok, siteden alınıyor ({SITE})...")
        anahtar = anahtari_siteden_al()
        anahtari_kaydet(anahtar)
        print(f"🔑 Kaydedildi: {ANAHTAR_DOSYASI}")
    return anahtar
