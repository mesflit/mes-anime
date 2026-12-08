"""Video anahtarını yenileme: bölümleri yeni anahtarla yeniden şifreler ve video deposunun git
geçmişini sıfırlar (eski anahtarla şifreli parçalar geçmişte kalmasın diye).

GitHub Actions'ta çalışır (.github/workflows/anahtar-yenile.yml), telefonda çalıştırılmaz.
Başlatmak için: python3 mes.py anahtar-yenile

İki adım:
  hazirla <sahip/depo>   Depoyu indirir, her parçayı ESKI anahtarla çözüp YENI anahtarla aynı IV ile
                         yeniden şifreler (videolar yeniden kodlanmaz, oynatma listeleri değişmez),
                         her parçayı iki kez doğrular ve yeni geçmişi geçici "anahtar-yenileme" dalına
                         parça parça gönderir. Ana dala DOKUNMAZ.
  bitir <sonuc.json>...  Tüm depolar hazırsa: ana dalların hâlâ başlangıçtaki commit'te olduğunu
                         doğrular, secret'ları yeni anahtara çevirir, ana dalları yeni geçmişe çeker,
                         geçici dalları siler ve siteyi yeniden yayınlar.

Ortam: ESKI_ANAHTAR, YENI_ANAHTAR (VIDEO_SECRET_KEY değerleri), GH_TOKEN (workflow izinli).
Gizli değerler hiçbir zaman yazdırılmaz.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

GECICI_DAL = "anahtar-yenileme"
PARTI_BAYT = 900 * 1024 * 1024          # GitHub tek push'ta 2 GB'tan fazlasını kabul etmez
TS_SENKRON = 0x47
TS_PAKET = 188


def hata(mesaj: str):
    print(f"::error::{mesaj}")
    sys.exit(1)


def calistir(*komut, cwd=None, girdi=None) -> str:
    r = subprocess.run([str(k) for k in komut], cwd=cwd, input=girdi, text=True, capture_output=True)
    if r.returncode != 0:
        hata(f"{' '.join(map(str, komut[:3]))} başarısız: {r.stderr.strip()[-2000:]}")
    return r.stdout.strip()


def aes_anahtari(gizli: str) -> bytes:
    return hashlib.sha256(gizli.strip().encode("utf-8")).digest()[:16]   # video.py ile aynı


def anahtarlar() -> tuple[bytes, bytes]:
    eski = os.environ.get("ESKI_ANAHTAR", "").strip()
    yeni = os.environ.get("YENI_ANAHTAR", "").strip()
    if not eski or not yeni:
        hata("ESKI_ANAHTAR veya YENI_ANAHTAR yok.")
    if eski == yeni:
        hata("Yeni anahtar eskisiyle aynı.")
    return aes_anahtari(eski), aes_anahtari(yeni)


# ---------- şifreleme ----------

def _coz(veri: bytes, anahtar: bytes, iv: bytes) -> bytes | None:
    """AES-128-CBC + PKCS7 çözer; anahtar yanlışsa (dolgu ya da TS yapısı bozuk) None."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    if not veri or len(veri) % 16:
        return None
    d = Cipher(algorithms.AES(anahtar), modes.CBC(iv)).decryptor()
    duz = d.update(veri) + d.finalize()
    dolgu = duz[-1]
    if not 1 <= dolgu <= 16 or duz[-dolgu:] != bytes([dolgu]) * dolgu:
        return None
    duz = duz[:-dolgu]
    if len(duz) % TS_PAKET or any(duz[i] != TS_SENKRON for i in range(0, len(duz), TS_PAKET)):
        return None
    return duz


def _sifrele(duz: bytes, anahtar: bytes, iv: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    dolgu = 16 - len(duz) % 16
    e = Cipher(algorithms.AES(anahtar), modes.CBC(iv)).encryptor()
    return e.update(duz + bytes([dolgu]) * dolgu) + e.finalize()


SIFRESIZ_IV = bytes(16)
ANAHTAR_SATIRI = '#EXT-X-KEY:METHOD=AES-128,URI="enc.key",IV=0x' + "00" * 16


def oynatma_listesi(m3u8: Path) -> list[tuple[Path, bytes | None]]:
    """(parça yolu, IV) listesi. IV yoksa HLS kuralı: sıra numarası (EXT-X-MEDIA-SEQUENCE + n).

    Hiç #EXT-X-KEY satırı olmayan (tamamen şifresiz) listede IV None döner. Karışık liste desteklenmez.
    """
    metin = m3u8.read_text(encoding="utf-8")
    if "#EXT-X-KEY" not in metin:
        return [(m3u8.parent / s.strip(), None) for s in metin.splitlines()
                if s.strip() and not s.startswith("#") and _parca_adi_gecerli(m3u8, s.strip())]
    parcalar, iv, sira, sifreli = [], None, 0, False
    for satir in m3u8.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if satir.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            sira = int(satir.split(":", 1)[1])
        elif satir.startswith("#EXT-X-KEY:"):
            yontem = re.search(r"METHOD=([A-Z0-9-]+)", satir)
            sifreli = bool(yontem and yontem[1] == "AES-128")
            if yontem and yontem[1] not in ("AES-128", "NONE"):
                hata(f"{m3u8}: desteklenmeyen şifreleme {yontem[1]}")
            m = re.search(r"IV=0[xX]([0-9a-fA-F]+)", satir)
            iv = bytes.fromhex(m[1].rjust(32, "0")) if m else None
        elif satir and not satir.startswith("#"):
            if not sifreli:
                hata(f"{m3u8}: aynı listede hem şifreli hem şifresiz parça var ({satir}); desteklenmiyor.")
            _parca_adi_gecerli(m3u8, satir)
            parcalar.append((m3u8.parent / satir, iv if iv is not None else sira.to_bytes(16, "big")))
            sira += 1
    return parcalar


def _parca_adi_gecerli(m3u8: Path, satir: str) -> bool:
    if "/" in satir or satir.startswith(("http:", "https:")):
        hata(f"{m3u8}: beklenmeyen parça yolu {satir}")
    return True


def _duz_ts_mi(veri: bytes) -> bool:
    return bool(veri) and len(veri) % TS_PAKET == 0 and all(
        veri[i] == TS_SENKRON for i in range(0, len(veri), TS_PAKET))


def _listeye_anahtar_ekle(m3u8: Path):
    """Şifresiz listeye ilk parçadan önce #EXT-X-KEY satırı ekler (IV=0, diğer bölümlerle aynı)."""
    satirlar = m3u8.read_text(encoding="utf-8").splitlines()
    i = next(n for n, s in enumerate(satirlar) if s.startswith("#EXTINF") or (s.strip() and not s.startswith("#")))
    satirlar.insert(i, ANAHTAR_SATIRI)
    m3u8.write_text("\n".join(satirlar) + "\n", encoding="utf-8")


def yeniden_sifrele(kok: Path, eski: bytes, yeni: bytes) -> tuple[int, set[str]]:
    """Tüm parçaları yerinde yeniden şifreler. Bir tanesi bile doğrulanamazsa hiçbir şey yazmadan durur.

    Şifresiz bölümler (ör. eskiden şifresiz eklenmiş bir sezon) de yeni anahtarla şifrelenir ve
    listelerine anahtar satırı eklenir. Dönüş: (parça sayısı, değişen .m3u8 yolları).
    """
    gorev: dict[Path, bytes | None] = {}
    sifresiz_listeler: list[Path] = []
    for m3u8 in sorted(kok.rglob("*.m3u8")):
        if ".git" in m3u8.parts:
            continue
        parcalar = oynatma_listesi(m3u8)
        if parcalar and parcalar[0][1] is None:
            sifresiz_listeler.append(m3u8)
        for yol, iv in parcalar:
            if not yol.is_file():
                hata(f"{yol.relative_to(kok)} oynatma listesinde var ama dosya yok.")
            if gorev.setdefault(yol, iv) != iv:
                hata(f"{yol.relative_to(kok)} iki listede farklı IV ile geçiyor.")
    tum_ts = {p for p in kok.rglob("*.ts") if ".git" not in p.parts}
    sahipsiz = tum_ts - set(gorev)
    if sahipsiz:
        hata(f"{len(sahipsiz)} .ts dosyası hiçbir oynatma listesinde yok (ör. {sorted(sahipsiz)[0].relative_to(kok)}).")
    if not gorev:
        hata("Hiç şifreli parça bulunamadı.")

    # 1) Önce hepsini doğrula (yanlış ESKI_ANAHTAR ile depoyu bozmamak için)
    for yol, iv in gorev.items():
        veri = yol.read_bytes()
        if iv is None:
            if not _duz_ts_mi(veri):
                hata(f"{yol.relative_to(kok)} şifresiz listede ama geçerli bir TS değil; hiçbir şey değişmedi.")
        elif _coz(veri, eski, iv) is None:
            hata(f"{yol.relative_to(kok)} eski anahtarla çözülemedi. ESKI_ANAHTAR yanlış olabilir; hiçbir şey değişmedi.")
    sifresiz = sum(1 for iv in gorev.values() if iv is None)
    print(f"✅ {len(gorev) - sifresiz} parça eski anahtarla doğrulandı"
          + (f", {sifresiz} şifresiz parça ({len(sifresiz_listeler)} liste) şifrelenecek" if sifresiz else ""))

    # 2) Yeniden şifrele ve yazılanı yeni anahtarla tekrar doğrula
    for i, (yol, iv) in enumerate(sorted(gorev.items())):
        if iv is None:
            duz, iv = yol.read_bytes(), SIFRESIZ_IV
        else:
            duz = _coz(yol.read_bytes(), eski, iv)
        yeni_veri = _sifrele(duz, yeni, iv)
        if _coz(yeni_veri, yeni, iv) != duz:
            hata(f"{yol.relative_to(kok)} yeniden şifreleme doğrulanamadı.")
        yol.write_bytes(yeni_veri)
        if (i + 1) % 1000 == 0:
            print(f"   {i + 1}/{len(gorev)}")
    for m3u8 in sifresiz_listeler:
        _listeye_anahtar_ekle(m3u8)
        if any(iv != SIFRESIZ_IV for _, iv in oynatma_listesi(m3u8)):
            hata(f"{m3u8.relative_to(kok)} anahtar satırı eklenemedi.")
    print(f"🔁 {len(gorev)} parça yeni anahtarla şifrelendi")
    return len(gorev), {str(m.relative_to(kok)) for m in sifresiz_listeler}


# ---------- git ----------

def _agac(cwd: Path) -> dict[str, str]:
    """yol -> blob (ls-tree)"""
    cikti = calistir("git", "ls-tree", "-r", "HEAD", cwd=cwd)
    return {s.split("\t", 1)[1]: s.split()[2] for s in cikti.splitlines()}


def hazirla(depo: str, is_klasoru: Path, uzak: str | None = None, sonuc: Path | None = None):
    eski, yeni = anahtarlar()
    uzak = uzak or f"https://github.com/{depo}.git"
    hedef = is_klasoru / depo.replace("/", "__")
    if hedef.exists():
        shutil.rmtree(hedef)
    print(f"⬇️  {depo} indiriliyor...")
    calistir("git", "clone", "-q", "--depth", "1", "--no-single-branch", uzak, hedef)
    dal = calistir("git", "symbolic-ref", "--short", "HEAD", cwd=hedef)
    eski_sha = calistir("git", "rev-parse", "HEAD", cwd=hedef)
    dallar = [d.split("refs/heads/")[1] for d in calistir("git", "ls-remote", "--heads", "origin", cwd=hedef).split()
              if d.startswith("refs/heads/")]
    etiketler = calistir("git", "ls-remote", "--tags", "origin", cwd=hedef)
    if any(d not in (dal, GECICI_DAL) for d in dallar) or etiketler:
        hata(f"{depo}: ana dal dışında dal/etiket var ({', '.join(dallar)}); eski geçmiş orada kalırdı. Önce onları sil.")
    eski_agac = _agac(hedef)

    # Eski geçmişi diskten at (yer açar), parçaları yerinde yeniden şifrele
    shutil.rmtree(hedef / ".git")
    sayi, degisen_listeler = yeniden_sifrele(hedef, eski, yeni)

    # Yeni geçmiş: önce .ts olmayan her şey, sonra parçalar ~900 MB'lık commit'ler halinde
    calistir("git", "init", "-q", "-b", dal, cwd=hedef)
    for k, v in (("user.name", "mes-anime"), ("user.email", "mes-anime@users.noreply.github.com"),
                 ("core.autocrlf", "false"), ("advice.addIgnoredFile", "false")):
        calistir("git", "config", k, v, cwd=hedef)
    calistir("git", "remote", "add", "origin", uzak, cwd=hedef)
    dosyalar = sorted(eski_agac)
    ts = [d for d in dosyalar if d.endswith(".ts")]
    diger = [d for d in dosyalar if not d.endswith(".ts")]
    partiler, parti, boyut = [diger], [], 0
    for d in ts:
        b = (hedef / d).stat().st_size
        if parti and boyut + b > PARTI_BAYT:
            partiler.append(parti)
            parti, boyut = [], 0
        parti.append(d)
        boyut += b
    if parti:
        partiler.append(parti)
    for i, p in enumerate(partiler, 1):
        for k in range(0, len(p), 500):
            calistir("git", "add", "-f", "--", *p[k:k + 500], cwd=hedef)
        mesaj = ("chore: bölümler yeni anahtarla yeniden şifrelendi" if i == len(partiler)
                 else f"chore: yeniden şifreleme {i}/{len(partiler)}")
        calistir("git", "commit", "-q", "--allow-empty", "-m", mesaj, cwd=hedef)
        zorla = ["--force"] if i == 1 else []          # önceki yarım kalmış denemenin geçici dalını ez
        calistir("git", "push", "-q", *zorla, "origin", f"HEAD:refs/heads/{GECICI_DAL}", cwd=hedef)
        print(f"⬆️  {i}/{len(partiler)} gönderildi")

    # Ağaç kontrolü: aynı dosyalar, .ts dışında hepsi birebir aynı
    yeni_agac = _agac(hedef)
    if set(yeni_agac) != set(eski_agac):
        hata(f"{depo}: dosya listesi değişti; ana dala dokunulmadı.")
    farkli = [d for d in eski_agac if not d.endswith(".ts") and d not in degisen_listeler
              and eski_agac[d] != yeni_agac[d]]
    if farkli:
        hata(f"{depo}: .ts olmayan dosyalar değişti ({farkli[:3]}); ana dala dokunulmadı.")
    yeni_sha = calistir("git", "rev-parse", "HEAD", cwd=hedef)
    uzak_sha = calistir("git", "ls-remote", "origin", f"refs/heads/{GECICI_DAL}", cwd=hedef).split()[0]
    if uzak_sha != yeni_sha:
        hata(f"{depo}: geçici dal beklenen commit'te değil.")
    sonuc_veri = {"depo": depo, "dal": dal, "eski_sha": eski_sha, "yeni_sha": yeni_sha, "parca": sayi,
                  "sifrelenen_liste": len(degisen_listeler)}
    (sonuc or is_klasoru / f"{depo.replace('/', '__')}.json").write_text(json.dumps(sonuc_veri), encoding="utf-8")
    print(f"✅ {depo}: hazır ({sayi} parça, geçici dal {GECICI_DAL} = {yeni_sha[:8]}). Ana dal henüz değişmedi.")
    shutil.rmtree(hedef)


def _gh(*arg, girdi=None) -> str:
    return calistir("gh", *arg, girdi=girdi)


def _yayindaki_ornek(depo: str, sha: str, yeni: bytes):
    """Gönderilen commit'ten rastgele birkaç parçayı GitHub'dan indirip yeni anahtarla çözer."""
    # Bölüm yolları mes.anime'den (büyük depoda ağaç API'si çok büyük/yarım dönüyor)
    katalog = urllib.request.urlopen(f"https://raw.githubusercontent.com/{depo}/{sha}/mes.anime", timeout=60).read()
    listeler = [f"{p}/index.m3u8" for p in re.findall(r'"path"\s*:\s*"(s\d+/ep\d+)"', katalog.decode("utf-8"))]
    if not listeler:
        hata(f"{depo}: mes.anime'de bölüm bulunamadı; örnek kontrolü yapılamadı.")
    for liste in random.sample(listeler, min(3, len(listeler))):
        icerik = urllib.request.urlopen(f"https://raw.githubusercontent.com/{depo}/{sha}/{liste}", timeout=60).read()
        tmp = Path("/tmp/_liste.m3u8")
        tmp.write_bytes(icerik)
        parcalar = oynatma_listesi(tmp)
        yol, iv = random.choice(parcalar)
        url = f"https://raw.githubusercontent.com/{depo}/{sha}/{liste.rsplit('/', 1)[0]}/{yol.name}"
        if _coz(urllib.request.urlopen(url, timeout=120).read(), yeni, iv) is None:
            hata(f"{depo}: {url} yeni anahtarla çözülemedi.")
    print(f"✅ {depo}: GitHub'daki örnek parçalar yeni anahtarla çözüldü")


def bitir(sonuc_dosyalari: list[Path], site_deposu: str):
    _, yeni = anahtarlar()
    yeni_gizli = os.environ["YENI_ANAHTAR"].strip()
    sonuclar = [json.loads(p.read_text(encoding="utf-8")) for p in sonuc_dosyalari]
    if not sonuclar:
        hata("Hazırlanan depo yok.")
    # 1) Her şey yerinde mi? (araya yeni bölüm push'u girdiyse dur: o bölüm kaybolurdu)
    for s in sonuclar:
        simdiki = json.loads(_gh("api", f"repos/{s['depo']}/git/ref/heads/{s['dal']}"))["object"]["sha"]
        s["tamam"] = simdiki == s["yeni_sha"]          # önceki bitir denemesinde çevrilmiş
        if s["tamam"]:
            continue
        if simdiki != s["eski_sha"]:
            hata(f"{s['depo']}: {s['dal']} başlangıçtan beri değişmiş. Hiçbir şey değişmedi; işi yeniden başlat.")
        gecici = json.loads(_gh("api", f"repos/{s['depo']}/git/ref/heads/{GECICI_DAL}"))["object"]["sha"]
        if gecici != s["yeni_sha"]:
            hata(f"{s['depo']}: geçici dal beklenen commit'te değil. Hiçbir şey değişmedi.")
        _yayindaki_ornek(s["depo"], s["yeni_sha"], yeni)
    # 2) Ana dalları yeni geçmişe çek (veri zaten GitHub'da; bu adım saniyeler sürer)
    for s in sonuclar:
        if s["tamam"]:
            print(f"ℹ️  {s['depo']}: {s['dal']} zaten yeni geçmişte")
            continue
        _gh("api", "-X", "PATCH", f"repos/{s['depo']}/git/refs/heads/{s['dal']}",
            "-f", f"sha={s['yeni_sha']}", "-F", "force=true")
        print(f"🔀 {s['depo']}: {s['dal']} yeni geçmişe çekildi")
    # 3) Secret'ları yeni anahtara çevir (değer stdin'den gider, loga düşmez)
    for d in [site_deposu] + [s["depo"] for s in sonuclar]:
        _gh("secret", "set", "VIDEO_SECRET_KEY", "-R", d, girdi=yeni_gizli)
        print(f"🔑 {d}: VIDEO_SECRET_KEY yenilendi")
    # 4) Geçici dalları sil, siteyi yeni anahtarla yayınla
    for s in sonuclar:       # önceki denemede silinmiş olabilir: hata sayma
        subprocess.run(["gh", "api", "-X", "DELETE", f"repos/{s['depo']}/git/refs/heads/{GECICI_DAL}"],
                       capture_output=True)
    _gh("workflow", "run", "deploy.yml", "-R", site_deposu)
    print("🚀 Site yeni anahtarla yayınlanıyor. Telefonda: python3 mes.py anahtar-yenile --bitti")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "hazirla":
        hazirla(sys.argv[2], Path(os.environ.get("IS_KLASORU", "/tmp/yenile")),
                uzak=os.environ.get("UZAK_ADRES") or None)
    elif len(sys.argv) >= 3 and sys.argv[1] == "bitir":
        bitir([Path(p) for p in sys.argv[2:]], os.environ.get("SITE_DEPOSU", "mesflit/mes-anime"))
    else:
        sys.exit(__doc__)
