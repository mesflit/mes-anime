"""Videoyu AES-128 şifreli HLS'e (index.m3u8 + seg_XXX.ts) çevirir.

Anahtar = SHA-256(VIDEO_SECRET_KEY)'in ilk 16 baytı. Site (index.html) aynı anahtarı
tarayıcıda üretir; bu türetmeyi değiştirirsen eski bölümler oynatılamaz.
"""
import functools
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from .ayar import calistir, cikti, kodlama_anahtari

PARCA_SURESI = 6  # saniye
NVENC_HIZ = {
    "ultrafast": "p1",
    "superfast": "p2",
    "veryfast": "p4",
    "faster": "p4",
    "fast": "p5",
    "medium": "p5",
    "slow": "p6",
    "slower": "p7",
}


def aes_anahtari(gizli: str) -> bytes:
    return hashlib.sha256(gizli.encode("utf-8")).digest()[:16]


@functools.lru_cache(maxsize=1)
def nvenc_var_mi() -> bool:
    """Bu cihazda NVIDIA NVENC (h264_nvenc) çalışıyor mu?"""
    try:
        r = subprocess.run(
            [
                "ffmpeg", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=256x256:r=1", "-t", "0.1",
                "-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-f", "null", "-",
            ],
            capture_output=True,
            timeout=15,
        )
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def kodlayici_sec(secim: str = "oto") -> str:
    """Kullanılacak video kodlayıcıyı döndürür: 'nvenc' veya 'cpu'."""
    if secim == "oto":
        return "nvenc" if nvenc_var_mi() else "cpu"
    return secim


def akislar(girdi: Path, tur: str) -> list:
    """ffprobe ile 'a' (ses) veya 's' (altyazı) akışlarını listeler."""
    j = cikti(["ffprobe", "-v", "error", "-select_streams", tur, "-show_entries",
               "stream=codec_name:stream_tags=language,title", "-of", "json", girdi])
    return json.loads(j or "{}").get("streams", [])


def ses_sec(girdi: Path) -> int:
    """Japonca ses varsa onu, yoksa ilk sesi seçer (ses sırası numarası)."""
    for i, s in enumerate(akislar(girdi, "a")):
        if s.get("tags", {}).get("language", "").lower() in ("jpn", "ja", "jp"):
            return i
    return 0


def hls_yap(girdi: Path, cikis: Path, hiz: str = "veryfast", kodlayici: str = "oto", sessiz: bool = False):
    """girdi videosunu cikis klasörüne şifreli HLS olarak yazar."""
    cikis.mkdir(parents=True, exist_ok=True)
    for eski in cikis.glob("seg_*.ts"):
        eski.unlink()
    ses = ses_sec(girdi)
    secilen = kodlayici_sec(kodlayici)
    if secilen == "nvenc":
        preset = hiz if hiz in {"p1", "p2", "p3", "p4", "p5", "p6", "p7"} else NVENC_HIZ.get(hiz, "p4")
        v_ayar = ["-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-rc", "vbr", "-cq", "31", "-maxrate", "2000k", "-bufsize", "4000k", "-preset", preset]
    else:
        v_ayar = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-preset", hiz]

    log_ayar = ["-v", "error"] if sessiz else ["-v", "warning", "-stats"]
    with tempfile.TemporaryDirectory() as tmp:
        anahtar = Path(tmp) / "enc.key"
        bilgi = Path(tmp) / "keyinfo.txt"
        anahtar.write_bytes(aes_anahtari(kodlama_anahtari()))
        bilgi.write_text(f"enc.key\n{anahtar}\n")  # oynatma listesine "enc.key" yazılır, dosya depoya girmez
        calistir([
            "ffmpeg", *log_ayar, "-y", "-i", girdi,
            "-map", "0:v:0", "-map", f"0:a:{ses}",
            *v_ayar,
            "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            "-hls_time", str(PARCA_SURESI), "-hls_playlist_type", "vod",
            "-hls_key_info_file", bilgi,
            "-hls_segment_filename", cikis / "seg_%03d.ts",
            cikis / "index.m3u8",
        ], sessiz=sessiz)
