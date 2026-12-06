"""Git işlemleri: video deposunu videolar olmadan klonlama, gönderme, yeni depo açma."""
import json
import shutil
from pathlib import Path

from .ayar import DEPOLAR_TXT, KOK, KULLANICI, calistir, cikti, depo_yolu, hata

SABLONLAR = Path(__file__).resolve().parent / "sablonlar"


def _git(depo: Path, *arg, sessiz=True):
    return calistir(["git", "-C", depo, *arg], sessiz=sessiz)


def kimlik_hazirla(depo: Path):
    """Depoda git user.name / user.email yoksa gh veya varsayılan kullanıcıyla ayarlar."""
    if cikti(["git", "-C", depo, "config", "user.name"]) and cikti(["git", "-C", depo, "config", "user.email"]):
        return
    ad, eposta = KULLANICI, f"{KULLANICI}@users.noreply.github.com"
    if shutil.which("gh"):
        j = cikti(["gh", "api", "user"])
        if j:
            try:
                u = json.loads(j)
                ad = u.get("login") or ad
                eposta = f"{u['id']}+{ad}@users.noreply.github.com" if u.get("id") else eposta
            except json.JSONDecodeError:
                pass
    _git(depo, "config", "user.name", ad)
    _git(depo, "config", "user.email", eposta)


def var_mi(depo: str) -> bool:
    """GitHub'da depo var mı? (Yoksa git şifre sormasın diye GIT_TERMINAL_PROMPT=0)"""
    import os
    import subprocess
    r = subprocess.run(["git", "ls-remote", f"https://github.com/{KULLANICI}/{depo}.git"],
                       capture_output=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    return r.returncode == 0


def klonla(depo: str) -> Path:
    """Depoyu ../<depo> klasörüne videolar (.ts) OLMADAN klonlar. Varsa videoları diskten kaldırır."""
    hedef = depo_yolu(depo)
    if (hedef / ".git").exists():
        _git(hedef, "config", "remote.origin.promisor", "true")
        _git(hedef, "config", "remote.origin.partialclonefilter", "blob:none")
    else:
        calistir(["git", "clone", "--filter=blob:none", "--no-checkout",
                  f"https://github.com/{KULLANICI}/{depo}.git", hedef])
    _git(hedef, "config", "advice.updateSparsePath", "false")
    _git(hedef, "config", "core.compression", "0")
    _git(hedef, "config", "pack.compression", "0")
    _git(hedef, "config", "pack.window", "0")
    _git(hedef, "sparse-checkout", "set", "--no-cone", "/*", "!*.ts")
    if cikti(["git", "-C", hedef, "rev-parse", "--verify", "HEAD"]):
        _git(hedef, "checkout")
    else:
        _git(hedef, "symbolic-ref", "HEAD", "refs/heads/main")   # boş depo: ilk dal main olsun
    kimlik_hazirla(hedef)
    print(f"📦 {hedef} hazır (videolar indirilmedi)")
    return hedef


def hazirla(depo: str) -> Path:
    """../<depo> yoksa klonlar, varsa olduğu gibi döndürür."""
    hedef = depo_yolu(depo)
    return hedef if (hedef / ".git").exists() else klonla(depo)


def olustur(depo: str):
    """GitHub'da herkese açık boş depo açar (gh gerekir)."""
    if var_mi(depo):
        print(f"ℹ️  github.com/{KULLANICI}/{depo} zaten var.")
        return
    if not shutil.which("gh"):
        hata(f"gh yok. Depoyu elle aç (herkese açık): https://github.com/new  ad: {depo}")
    calistir(["gh", "repo", "create", f"{KULLANICI}/{depo}", "--public"])


def resize_kur(depo: Path):
    """480p kopya betiği ve GitHub Actions iş akışını depoya kopyalar (yoksa)."""
    if not SABLONLAR.is_dir():
        return
    wf = depo / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    for kaynak, hedef in [
        (SABLONLAR / "resize.py", depo / "resize.py"),
        (SABLONLAR / "resize.yml", wf / "resize.yml"),
    ]:
        if kaynak.is_file() and not hedef.exists():
            shutil.copy2(kaynak, hedef)


def gonder(depo: Path, mesaj: str, yollar: list[str] | None = None) -> bool:
    """Değişiklikleri commit + push eder, yüklenen videoları diskten siler."""
    kimlik_hazirla(depo)
    if yollar:
        _git(depo, "add", "--sparse", "--", *yollar)
    else:
        _git(depo, "add", "--sparse", "-A")
    if not cikti(["git", "-C", depo, "diff", "--cached", "--name-only"]):
        print("ℹ️  Gönderilecek değişiklik yok.")
        return False
    _git(depo, "commit", "-q", "-m", mesaj)
    print(f"⬆️  {depo.name}: gönderiliyor ({mesaj})...")
    _git(depo, "push", "-q", "-u", "origin", "HEAD", sessiz=False)
    _git(depo, "sparse-checkout", "reapply")                     # .ts dosyalarını diskten sil
    print(f"✅ {depo.name}: gönderildi ({mesaj})")
    return True


def sitede_mi(depo: str) -> bool:
    """data/depolar.txt'de bu depo var mı? ('a + b' ve 'id = a + b' satırlarını da tanır.)"""
    if not DEPOLAR_TXT.exists():
        return False
    hedef = f"{KULLANICI}/{depo}"
    for satir in DEPOLAR_TXT.read_text(encoding="utf-8").splitlines():
        temiz = satir.split("#")[0].strip()
        if not temiz:
            continue
        if "=" in temiz and "/" not in temiz.split("=", 1)[0]:
            temiz = temiz.split("=", 1)[1].strip()
        for parca in temiz.split("+"):
            if parca.strip().split("@")[0] == hedef:
                return True
    return False


def siteye_ekle(depo: str, gonder_mi: bool = True):
    """data/depolar.txt'ye depoyu ekler ve mes-anime'yi gönderir."""
    if sitede_mi(depo):
        return
    mevcut = DEPOLAR_TXT.read_text(encoding="utf-8") if DEPOLAR_TXT.exists() else ""
    DEPOLAR_TXT.write_text(mevcut.rstrip("\n") + f"\n{KULLANICI}/{depo}\n", encoding="utf-8")
    print(f"➕ data/depolar.txt: {KULLANICI}/{depo}")
    if gonder_mi:
        kimlik_hazirla(KOK)
        _git(KOK, "add", DEPOLAR_TXT)
        _git(KOK, "commit", "-q", "-m", f"feat: {depo} siteye eklendi")
        _git(KOK, "push", "-q", "origin", "HEAD", sessiz=False)
        print("✅ mes-anime gönderildi")
