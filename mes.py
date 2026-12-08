#!/usr/bin/env python3
"""mes-anime yönetim aracı. Tüm işler tek komutla:

  Sihirbaz (adım adım sorarak yeni anime/bölüm ekler):
    python3 mes.py sihirbaz

  Tek komutla yeni anime + tüm bölümler (kapak ve kategori AniList'ten otomatik bulunur):
    python3 mes.py yeni deathnote "Death Note" --kaynak ~/İndirilenler/deathnote/

  Sadece yeni anime deposu aç:
    python3 mes.py yeni deathnote "Death Note" --kategori Gerilim --kapak kapak.jpg

  Bölüm ekle (GPU varsa otomatik NVENC + paralel kodlama; yarıda kaldıysa --devam):
    python3 mes.py ekle deathnote ~/İndirilenler/deathnote/
    python3 mes.py ekle deathnote ~/İndirilenler/deathnote/ --devam
    python3 mes.py ekle opm bolum.mkv --sezon 3 --bolum 13 --baslik "Final"

  Diğer:
    python3 mes.py sifre                 # sitenin bugünkü şifresi (her gün 00:00'da değişir)
    python3 mes.py kilit-kur             # günlük şifreyi ilk kez kur (bir kez)
    python3 mes.py anahtar               # video anahtarını siteden alıp bu cihaza kaydet
    python3 mes.py anahtar-yenile        # video anahtarını yenile, tüm bölümleri yeniden şifrele
    python3 mes.py guncelle opm          # klasörlere bakıp mes.anime'yi yenile ve gönder
    python3 mes.py klonla opm            # depoyu videolar olmadan ../opm'a indir
    python3 mes.py altyazi temizle opm   # tüm .vtt'leri temizle
    python3 mes.py altyazi cevir opm     # tr.vtt olmayan bölümleri çevir

Gönderme (git push) istemezsen her komuta --gonderme ekle.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from araclar import altyazi, ayar, depo, katalog, video
from araclar.ayar import VIDEO_UZANTILARI, gizli_anahtar, hata


def dogal_sira(p: Path):
    """bolum2 < bolum10 olacak şekilde sıralama anahtarı."""
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", p.name)]


def videolari_bul(yol: Path) -> list:
    if yol.is_file():
        return [yol]
    if yol.is_dir():
        return sorted((f for f in yol.iterdir() if f.suffix.lower() in VIDEO_UZANTILARI), key=dogal_sira)
    hata(f"{yol} bulunamadı")


def slug_yap(ad: str) -> str:
    """'Death Note!' -> 'deathnote' benzeri depo adı önerisi."""
    cev = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = re.sub(r"[^a-z0-9]+", "", ad.translate(cev).lower())
    return s or "anime"


def _bolum_hazirla(no: int, v: Path, gecici: Path, a, kodlayici: str, sessiz: bool):
    """Tek bölümü geçici klasörde şifreler ve altyazılarını hazırlar."""
    t0 = time.monotonic()
    if gecici.exists():
        shutil.rmtree(gecici)
    gecici.mkdir(parents=True, exist_ok=True)
    video.hls_yap(v, gecici, a.hiz, kodlayici=kodlayici, sessiz=sessiz)
    altyazi.hazirla(v, gecici, a.altyazi, turkce=not a.ceviri_yok, sessiz=sessiz)
    sure = int(time.monotonic() - t0)
    mb = sum(f.stat().st_size for f in gecici.glob("*.ts")) / (1024 * 1024)
    diller = ",".join(sorted(f.stem for f in gecici.glob("*.vtt"))) or "yok"
    print(f"🎞️  s{a.sezon}/ep{no} hazır ({sure} sn, {mb:.0f} MB, altyazı: {diller}) ← {v.name}")
    return gecici


def _bolum_yerlestir(yol: Path, klasor: str, gecici: Path, baslik: str | None, gonder: bool, mesaj: str):
    """Hazır geçici klasörü depoya taşır, mes.anime'yi günceller ve isteğe bağlı gönderir."""
    hedef = yol / klasor
    hedef.parent.mkdir(parents=True, exist_ok=True)
    if hedef.exists():
        shutil.rmtree(hedef)
    shutil.move(str(gecici), str(hedef))
    katalog.guncelle(yol, basliklar={klasor: baslik} if baslik else None)
    if gonder:
        depo.gonder(yol, mesaj, yollar=[klasor, katalog.DOSYA])


# ---------- komutlar ----------

def k_yeni(a):
    ad = a.ad or a.depo
    kategori = a.kategori
    kapak = a.kapak
    bulunan = katalog.anime_bilgisi_bul(ad)
    if not kapak and bulunan.get("kapak"):
        kapak = bulunan["kapak"]
        print("🖼️  Kapak otomatik bulundu (AniList)")
    if not kategori and bulunan.get("kategori"):
        kategori = bulunan["kategori"]
        print(f"🏷️  Kategori otomatik seçildi: {kategori}")
    ek_bilgi = {
        "genres": bulunan.get("turler"),
        "year": bulunan.get("yil"),
        "score": bulunan.get("puan"),
        "description": bulunan.get("ozet"),
    }

    depo.olustur(a.depo)
    yol = depo.hazirla(a.depo)
    if not a.resize_yok:
        depo.resize_kur(yol)
    katalog.guncelle(yol, ad, kategori or "Anime", kapak, ek=ek_bilgi, kimlik=a.kimlik)
    if a.gonder:
        depo.gonder(yol, f"feat: {ad} eklendi")

    if a.kaynak:
        ekle_arg = argparse.Namespace(
            depo=a.depo,
            kaynak=a.kaynak,
            sezon=a.sezon,
            bolum=a.bolum,
            baslik=None,
            altyazi=None,
            ceviri_yok=a.ceviri_yok,
            hiz=a.hiz,
            kodlayici=a.kodlayici,
            paralel=a.paralel,
            devam=True,
            gonder=a.gonder,
        )
        k_ekle(ekle_arg)
        depo.siteye_ekle(a.depo, a.gonder)
        return

    depo.siteye_ekle(a.depo, a.gonder)
    print(f"\n🎉 Hazır. Bölüm eklemek için:\n   python3 mes.py ekle {a.depo} <video veya klasör>")


def k_ekle(a):
    ayar.kodlama_anahtari()                           # anahtar yoksa ya da eskiyse en başta dur
    videolar = videolari_bul(Path(a.kaynak))
    if not videolar:
        hata(f"{a.kaynak} içinde video yok")
    if len(videolar) > 1 and (a.baslik or a.altyazi):
        hata("--baslik ve --altyazi sadece tek dosya eklerken kullanılabilir")
    yol = depo.hazirla(a.depo)
    if not katalog.oku(yol).get("title"):
        hata(f"{a.depo} için mes.anime yok. Önce: python3 mes.py yeni {a.depo} \"Anime Adı\"")

    if a.devam:
        mevcut = {b for s, b, _ in katalog.bolumler(yol) if s == a.sezon}
        basla = a.bolum or 1
        isler = [(basla + i, v) for i, v in enumerate(videolar) if (basla + i) not in mevcut]
        if not isler:
            print(f"✅ {a.depo} {a.sezon}. sezonda tüm {len(videolar)} bölüm zaten ekli.")
            return
    else:
        basla = a.bolum or katalog.sonraki_bolum(yol, a.sezon)
        isler = [(basla + i, v) for i, v in enumerate(videolar)]

    kodlayici = video.kodlayici_sec(a.kodlayici)
    paralel = a.paralel if a.paralel > 0 else (3 if kodlayici == "nvenc" and len(isler) > 1 else 1)

    print(f"🎬 {len(isler)} bölüm -> {a.depo} {a.sezon}. sezon | kodlayıcı: {kodlayici} | paralel: {paralel}")
    for no, v in isler:
        print(f"   {a.sezon}x{no:02d}  {v.name}")

    # Tek bölümse doğrudan ve canlı ilerleme çubuğuyla işle
    if len(isler) == 1:
        no, v = isler[0]
        klasor = f"s{a.sezon}/ep{no}"
        print(f"\n━━ [1/1] {klasor} ← {v.name}")
        video.hls_yap(v, yol / klasor, a.hiz, kodlayici=kodlayici, sessiz=False)
        altyazi.hazirla(v, yol / klasor, a.altyazi, turkce=not a.ceviri_yok, sessiz=False)
        katalog.guncelle(yol, basliklar={klasor: a.baslik} if a.baslik else None)
        if a.gonder:
            depo.gonder(yol, f"feat: S{a.sezon} B{no}", yollar=[klasor, katalog.DOSYA])
    else:
        # Birden fazla bölüm: paralel kodlama + sıralı commit/push (disk taşmaz, upload ve encode örtüşür)
        tmp_kok = yol.parent / f".mes_gecici_{a.depo}"
        tmp_kok.mkdir(parents=True, exist_ok=True)
        max_aktif = paralel + 1
        kuyruk = deque()
        it = iter(isler)
        tamam = 0
        try:
            with ThreadPoolExecutor(max_workers=paralel) as havuz:
                def doldur():
                    while len(kuyruk) < max_aktif:
                        try:
                            no, v = next(it)
                        except StopIteration:
                            break
                        gecici = tmp_kok / f"s{a.sezon}_ep{no}"
                        kuyruk.append((no, v, havuz.submit(_bolum_hazirla, no, v, gecici, a, kodlayici, True)))

                doldur()
                while kuyruk:
                    no, v, fut = kuyruk.popleft()
                    gecici = fut.result()
                    doldur()                          # bu bölüm push edilirken yenisi hemen kodlanmaya başlasın
                    tamam += 1
                    klasor = f"s{a.sezon}/ep{no}"
                    print(f"\n━━ [{tamam}/{len(isler)}] {klasor} yerleştiriliyor...")
                    _bolum_yerlestir(yol, klasor, gecici, a.baslik, a.gonder, f"feat: S{a.sezon} B{no}")
        finally:
            shutil.rmtree(tmp_kok, ignore_errors=True)

    if not depo.sitede_mi(a.depo):
        print(f"\n⚠️  {a.depo} sitede listelenmiyor. Eklemek için: python3 mes.py yeni {a.depo} \"Ad\"")
    print("\n🎉 Bitti." + (" Birkaç dakika içinde sitede görünür." if a.gonder else " (gönderilmedi)"))


def k_sihirbaz(a):
    """Adım adım Türkçe sorularla yeni anime veya bölüm ekler."""
    print("✨ MesAnime Sihirbazı\n")
    islem = (input("Ne yapmak istersin? [1] Yeni anime ekle  [2] Var olan animeye bölüm ekle (1): ").strip() or "1")
    if islem == "2":
        d = input("Depo adı (ör. opm, deathnote): ").strip()
        if not d:
            hata("Depo adı boş olamaz")
        kaynak = input("Video dosyası veya klasör yolu: ").strip().strip("'\"")
        sezon = int(input("Sezon numarası (1): ").strip() or "1")
        devam = (input("Zaten ekli bölümler atlansın mı? [E/h] (E): ").strip().lower() != "h")
        k_ekle(argparse.Namespace(
            depo=d, kaynak=kaynak, sezon=sezon, bolum=None, baslik=None, altyazi=None,
            ceviri_yok=False, hiz="veryfast", kodlayici="oto", paralel=0, devam=devam, gonder=a.gonder,
        ))
        return

    ad = input("Anime adı (ör. Death Note): ").strip()
    if not ad:
        hata("Anime adı boş olamaz")
    oneri = slug_yap(ad)
    d = input(f"GitHub depo adı ({oneri}): ").strip() or oneri
    kimlik = input("Mevcut bir animeyle birleşsin mi? Ortak kimlik (ör. bleach, yoksa boş bırak): ").strip() or None
    kategori = input("Kategori (boş bırakırsan AniList'ten otomatik bulunur): ").strip() or None
    kapak = input("Kapak dosya yolu/URL (boş bırakırsan AniList'ten otomatik indirilir): ").strip().strip("'\"") or None
    kaynak = input("Video klasörü/dosyası (şimdi eklemeyeceksen boş bırak): ").strip().strip("'\"") or None
    sezon = int(input("Başlangıç sezon numarası (1): ").strip() or "1") if kaynak else 1
    k_yeni(argparse.Namespace(
        depo=d, ad=ad, kimlik=kimlik, kategori=kategori, kapak=kapak, kaynak=kaynak,
        sezon=sezon, bolum=None, ceviri_yok=False, hiz="veryfast",
        kodlayici="oto", paralel=0, resize_yok=False, gonder=a.gonder,
    ))


def k_guncelle(a):
    yol = depo.hazirla(a.depo)
    katalog.guncelle(yol)
    if a.gonder:
        depo.gonder(yol, "chore: mes.anime güncellendi")


def k_klonla(a):
    depo.klonla(a.depo)


def k_anahtar(a):
    site = ayar.anahtari_siteden_al()
    yerel = os.environ.get("VIDEO_SECRET_KEY", "").strip() or \
        (ayar.ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip() if ayar.ANAHTAR_DOSYASI.exists() else "")
    if yerel and yerel != site:
        print("⚠️  Bu cihazdaki anahtar sitedekiyle AYNI DEĞİL! Bu cihazla şifrelenen bölümler sitede oynamaz.")
        if os.environ.get("VIDEO_SECRET_KEY"):
            print("   VIDEO_SECRET_KEY ortam değişkenini kaldır (~/.bashrc), sitedeki kullanılacak.")
    ayar.anahtari_kaydet(site)
    print(f"🔑 Sitedeki anahtar bu cihaza kaydedildi: {ayar.ANAHTAR_DOSYASI} ({site[:4]}...{site[-4:]})")
    if a.goster:
        print(site)


def k_sifre(a):
    from araclar import kilit
    ana = ayar.ana_anahtar()
    gun = kilit.bugun(1 if a.yarin else 0)
    print(f"🔑 {gun} şifresi:  {kilit.gunluk_sifre(ana, gun)}")
    if a.yarin:
        return
    # Site bugünün kilidini taşıyor mu? (gece yayını çalışmadıysa şifre sitede işe yaramaz)
    import urllib.request
    try:
        with urllib.request.urlopen(ayar.SITE, timeout=20) as r:
            k = kilit.sayfadan_kilit(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        print(f"ℹ️  Site kontrol edilemedi ({e}).")
        return
    gunler = [x["gun"] for x in (k or {}).get("kayitlar", [])]
    if gun not in gunler:
        print(f"⚠️  Sitede bugünün kilidi yok (sitede: {', '.join(gunler) or 'kilit yok'}).")
        print(f"   Gece yayını çalışmamış olabilir. Yeniden yayınla: gh workflow run deploy.yml -R {ayar.KULLANICI}/mes-anime")


def _video_depolari() -> list[str]:
    depolar = []
    for satir in ayar.DEPOLAR_TXT.read_text(encoding="utf-8").splitlines():
        satir = satir.split("#", 1)[0]
        for sahip, ad in re.findall(r"([\w.-]+)/([\w.-]+)", satir):
            if f"{sahip}/{ad}" not in depolar:
                depolar.append(f"{sahip}/{ad}")
    return depolar


def _secret_yaz(depo_adi: str, ad: str, deger: str):
    """gh secret set: değer komut satırına değil stdin'e verilir (ps/geçmişte görünmez)."""
    r = subprocess.run(["gh", "secret", "set", ad, "-R", depo_adi], input=deger, text=True,
                       capture_output=True)
    if r.returncode != 0:
        hata(f"{depo_adi}: {ad} yazılamadı: {r.stderr.strip()}")
    print(f"✅ {depo_adi}: {ad} secret'ı yazıldı")


def k_kilit_kur(a):
    import secrets as _secrets
    from araclar import kilit
    if not shutil.which("gh"):
        hata("gh (GitHub CLI) gerekli. Termux: pkg install gh && gh auth login")
    site_deposu = f"{ayar.KULLANICI}/mes-anime"
    ana = "" if a.yeni else ayar.ana_anahtar(zorunlu=False)
    if ana:
        print(f"🔑 Bu cihazdaki ana anahtar kullanılıyor ({ayar.ANA_ANAHTAR_DOSYASI}). Yenisi için: --yeni")
    else:
        ana = _secrets.token_hex(32)
        ayar.gizli_dosya_yaz(ayar.ANA_ANAHTAR_DOSYASI, ana)
        print(f"🔑 Yeni ana anahtar üretildi ve kaydedildi: {ayar.ANA_ANAHTAR_DOSYASI}")
        if a.yeni:
            print("   Eski şifreler artık çalışmayacak. Diğer cihazlarındaki bu dosyayı da güncelle.")
    _secret_yaz(site_deposu, "SITE_SIFRE_ANAHTARI", ana)

    # Video depolarındaki 480p iş akışı (resize.yml) anahtarı eskiden siteden okuyordu; artık
    # sitede açık anahtar olmadığı için her video deposuna secret olarak verilir.
    video_anahtari = gizli_anahtar()
    for d in _video_depolari():
        _secret_yaz(d, "VIDEO_SECRET_KEY", video_anahtari)

    if a.gonder:
        r = subprocess.run(["gh", "workflow", "run", "deploy.yml", "-R", site_deposu]).returncode
        print("🚀 Site yeniden yayınlanıyor (1-2 dk)." if r == 0 else
              f"⚠️  Yayını elle başlat: gh workflow run deploy.yml -R {site_deposu}")
    print(f"\n🔒 Bugünün şifresi: {kilit.gunluk_sifre(ana, kilit.bugun())}   (her gün: python3 mes.py sifre)")
    print(f"⚠️  {ayar.ANA_ANAHTAR_DOSYASI} ve {ayar.ANAHTAR_DOSYASI} dosyalarının yedeğini bir şifre "
          "yöneticisinde sakla. İkisi de kaybolursa yeni bölüm eklenemez.")


YENI_ANAHTAR_DOSYASI = ayar.YENI_ANAHTAR_DOSYASI


def k_anahtar_yenile(a):
    """Yeni video anahtarı üretir ve GitHub'daki yenileme iş akışını başlatır (araclar/yenile.py)."""
    site_deposu = f"{ayar.KULLANICI}/mes-anime"
    if a.bitti:
        if not YENI_ANAHTAR_DOSYASI.exists():
            hata(f"{YENI_ANAHTAR_DOSYASI} yok; yenileme başlatılmamış.")
        yeni = YENI_ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip()
        sitedeki = ayar.anahtari_siteden_al()
        if sitedeki != yeni:
            hata("Site henüz yeni anahtarla yayınlanmamış. İş akışı bitti mi? Birkaç dakika sonra tekrar dene:\n"
                 f"   https://github.com/{site_deposu}/actions/workflows/anahtar-yenile.yml")
        eski_yedek = ayar.ANAHTAR_DOSYASI.with_name(".mes-anime-anahtar-eski")
        if ayar.ANAHTAR_DOSYASI.exists():
            ayar.gizli_dosya_yaz(eski_yedek, ayar.ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip())
        ayar.anahtari_kaydet(yeni)
        YENI_ANAHTAR_DOSYASI.unlink()
        print(f"✅ Yeni anahtar bu cihaza kaydedildi: {ayar.ANAHTAR_DOSYASI}")
        print(f"   Eski anahtarın yedeği: {eski_yedek} (her şey çalışınca silebilirsin)")
        print("   Diğer cihazlarında: python3 mes.py anahtar")
        print("   Video depolarının geçmişi değişti: o cihazlardaki eski video klasörlerini silip yeniden klonla")
        print("   (python3 mes.py klonla <depo>).")
        return

    if not shutil.which("gh"):
        hata("gh (GitHub CLI) gerekli. Termux: pkg install gh && gh auth login")
    if a.sadece_bitir:
        if not YENI_ANAHTAR_DOSYASI.exists():
            hata(f"{YENI_ANAHTAR_DOSYASI} yok; önce python3 mes.py anahtar-yenile")
        calisma = subprocess.run(
            ["gh", "run", "list", "-R", site_deposu, "--workflow", "anahtar-yenile.yml", "-L", "1",
             "--json", "databaseId", "-q", ".[0].databaseId"], capture_output=True, text=True).stdout.strip()
        if not calisma:
            hata("Önceki çalışma bulunamadı.")
        token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
        _secret_yaz(site_deposu, "VIDEO_SECRET_KEY_YENI", YENI_ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip())
        _secret_yaz(site_deposu, "YENILEME_TOKEN", token)
        r = subprocess.run(["gh", "workflow", "run", "anahtar-yenile.yml", "-R", site_deposu,
                            "-f", f"onceki_calisma={calisma}"]).returncode
        if r != 0:
            hata("İş akışı başlatılamadı.")
        print(f"🚀 Sadece bitir adımı başladı (hazırlanmış çalışma: {calisma}). Birkaç dakika sürer.")
        print(f"   https://github.com/{site_deposu}/actions/workflows/anahtar-yenile.yml")
        print("   Bitince: python3 mes.py anahtar-yenile --bitti")
        return
    eski = gizli_anahtar()
    print("⚠️  Bu işlem:")
    print("   • bütün bölümleri yeni anahtarla yeniden şifreler (GitHub Actions'ta, telefonda değil),")
    print("   • video depolarının git geçmişini SIFIRLAR (geri alınamaz),")
    print("   • bitene kadar yeni bölüm EKLEME; bitişte site birkaç dakika oynatmayabilir.")
    if input("Devam etmek için EVET yaz: ").strip() != "EVET":
        hata("Vazgeçildi.")
    if YENI_ANAHTAR_DOSYASI.exists():
        yeni = YENI_ANAHTAR_DOSYASI.read_text(encoding="utf-8").strip()
        print(f"🔑 Daha önce üretilen yeni anahtar kullanılıyor ({YENI_ANAHTAR_DOSYASI}).")
    else:
        import secrets as _secrets
        yeni = _secrets.token_hex(32)
        ayar.gizli_dosya_yaz(YENI_ANAHTAR_DOSYASI, yeni)       # önce diske: kaybolmasın
        print(f"🔑 Yeni anahtar üretildi ve kaydedildi: {YENI_ANAHTAR_DOSYASI}")
    if yeni == eski:
        hata("Yeni anahtar eskisiyle aynı olamaz.")
    token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    if not token:
        hata("gh oturumu yok: gh auth login")
    _secret_yaz(site_deposu, "VIDEO_SECRET_KEY_YENI", yeni)
    _secret_yaz(site_deposu, "YENILEME_TOKEN", token)          # iş akışı bitince kendini siler
    r = subprocess.run(["gh", "workflow", "run", "anahtar-yenile.yml", "-R", site_deposu]).returncode
    if r != 0:
        hata(f"İş akışı başlatılamadı: gh workflow run anahtar-yenile.yml -R {site_deposu}")
    print("🚀 Başladı. İlerleme: "
          f"https://github.com/{site_deposu}/actions/workflows/anahtar-yenile.yml")
    print("   Bitince (yeşil tik): python3 mes.py anahtar-yenile --bitti")


def k_altyazi(a):
    yol = depo.hazirla(a.depo)
    klasorler = sorted(p.parent for p in yol.glob("s*/ep*/index.m3u8"))
    for k in klasorler:
        if a.islem == "temizle":
            for f in k.glob("*.vtt"):
                print(f"🧹 {f.relative_to(yol)}: {altyazi.dosyayi_temizle(f)} satır")
        elif (k / "en.vtt").exists() and (a.hepsi or not (k / "tr.vtt").exists()):
            print(f"🇹🇷 {k.relative_to(yol)}")
            try:
                altyazi.cevir(k / "en.vtt", k / "tr.vtt")
            except RuntimeError as e:
                print(f"⚠️  {e}, atlandı")
    katalog.guncelle(yol)
    if a.gonder:
        depo.gonder(yol, f"chore: altyazılar ({a.islem})")


def main():
    for akis in (sys.stdout, sys.stderr):          # Windows konsolunda emoji/Türkçe hata vermesin
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = p.add_subparsers(dest="komut", metavar="komut")

    def komut(ad, fonk, yardim):
        k = alt.add_parser(ad, help=yardim)
        k.add_argument("--gonderme", dest="gonder", action="store_false", help="git push yapma")
        k.set_defaults(fonk=fonk)
        return k

    komut("sihirbaz", k_sihirbaz, "adım adım sorarak yeni anime veya bölüm ekle")

    k = komut("yeni", k_yeni, "yeni anime: depo aç, kapak/mes.anime/480p kur, isteğe bağlı bölümleri ekle")
    k.add_argument("depo", help="depo adı (sitedeki kimlik olur, sonradan değiştirme!) örn: deathnote")
    k.add_argument("ad", nargs="?", help='anime adı, örn: "Death Note"')
    k.add_argument("--kimlik", help="çoklu depo birleştirme: birden fazla depoyu aynı sitede tek anime yapmak için ortak kimlik (ör. bleach)")
    k.add_argument("--kategori", help="boş bırakılırsa AniList'ten otomatik bulunur")
    k.add_argument("--kapak", help="yerel dosya veya URL (boş bırakılırsa AniList'ten otomatik indirilir)")
    k.add_argument("--kaynak", help="video dosyası veya klasör (verilirse bölümler de hemen eklenir)")
    k.add_argument("--sezon", type=int, default=1, help="sezon numarası (varsayılan 1)")
    k.add_argument("--bolum", type=int, help="ilk bölüm numarası")
    k.add_argument("--ceviri-yok", action="store_true", help="İngilizceden Türkçe çeviri yapma")
    k.add_argument("--hiz", default="veryfast", help="ffmpeg preset: ultrafast/veryfast/medium")
    k.add_argument("--kodlayici", choices=["oto", "nvenc", "cpu"], default="oto", help="video kodlayıcı (varsayılan: oto)")
    k.add_argument("--paralel", type=int, default=0, help="aynı anda kodlanacak bölüm (0: otomatik)")
    k.add_argument("--resize-yok", action="store_true", help="480p resize.py / Actions iş akışını ekleme")

    k = komut("ekle", k_ekle, "video(lar)ı şifreleyip bölüm olarak ekle")
    k.add_argument("depo")
    k.add_argument("kaynak", help="video dosyası veya videoların olduğu klasör")
    k.add_argument("--sezon", type=int, default=1, help="sezon numarası (varsayılan 1)")
    k.add_argument("--bolum", type=int, help="ilk bölüm numarası (varsayılan: sezonun son bölümü + 1)")
    k.add_argument("--baslik", help="bölüm başlığı (varsayılan: N. Sezon M. Bölüm)")
    k.add_argument("--altyazi", action="append", help="hazır altyazı, örn: tr:altyazi.srt (tekrar verilebilir)")
    k.add_argument("--ceviri-yok", action="store_true", help="İngilizceden Türkçe çeviri yapma")
    k.add_argument("--hiz", default="veryfast", help="ffmpeg preset: ultrafast/veryfast/medium")
    k.add_argument("--kodlayici", choices=["oto", "nvenc", "cpu"], default="oto", help="video kodlayıcı (varsayılan: oto)")
    k.add_argument("--paralel", type=int, default=0, help="aynı anda kodlanacak bölüm (0: otomatik)")
    k.add_argument("--devam", action="store_true", help="klasörde zaten ekli bölümleri atlayıp kaldığı yerden devam et")

    k = komut("guncelle", k_guncelle, "klasörlere bakıp mes.anime'yi yenile")
    k.add_argument("depo")

    k = komut("klonla", k_klonla, "depoyu videolar olmadan ../<depo>'ya indir")
    k.add_argument("depo")

    k = komut("sifre", k_sifre, "sitenin bugünkü şifresini göster")
    k.add_argument("--yarin", action="store_true", help="yarının şifresini göster")

    k = komut("kilit-kur", k_kilit_kur, "günlük şifreyi kur: ana anahtarı üret, GitHub secret'larını yaz, siteyi yayınla")
    k.add_argument("--yeni", action="store_true", help="yeni ana anahtar üret (eski şifreler geçersiz olur)")

    k = komut("anahtar-yenile", k_anahtar_yenile, "video anahtarını yenile, bölümleri yeniden şifrele, video depolarının geçmişini sıfırla")
    k.add_argument("--bitti", action="store_true", help="iş akışı bitince: yeni anahtarı bu cihaza kaydet")
    k.add_argument("--sadece-bitir", action="store_true",
                   help="hazırlık bitti ama son adım hata verdiyse: sadece son adımı yeniden çalıştır")

    k = komut("anahtar", k_anahtar, "video anahtarını siteden alıp bu cihaza kaydet / kontrol et")
    k.add_argument("--goster", action="store_true", help="anahtarı ekrana yaz (not almak için)")

    k = komut("altyazi", k_altyazi, "altyazı temizle / çevir")
    k.add_argument("islem", choices=["temizle", "cevir"])
    k.add_argument("depo")
    k.add_argument("--hepsi", action="store_true", help="cevir: var olan tr.vtt'lerin de üzerine yaz")

    a = p.parse_args()
    if not a.komut:
        if sys.stdin.isatty():
            k_sihirbaz(argparse.Namespace(gonder=True))
            return
        p.print_help()
        return
    try:
        a.fonk(a)
    except KeyboardInterrupt:
        sys.exit("\n⛔ Durduruldu. Kaldığın yerden devam etmek için aynı komutu --devam ile çalıştır.")


if __name__ == "__main__":
    main()
