"""Blu-ray PGS (.sup) resim altyazılarını çözüp Tesseract OCR ile metne çevirir.

Harici Python paketi gerekmez (sadece stdlib + sistemde kurulu `tesseract`).
"""
from concurrent.futures import ThreadPoolExecutor
import functools
import hashlib
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path


@functools.lru_cache(maxsize=8)
def ocr_var_mi(dil: str = "eng") -> bool:
    """tesseract ve istenen dil paketi (ör. eng, tur) kurulu mu?"""
    if not shutil.which("tesseract"):
        return False
    try:
        r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=10)
        diller = {s.strip().lower() for s in (r.stdout + "\n" + r.stderr).splitlines()}
        return dil.lower() in diller
    except (OSError, subprocess.SubprocessError):
        return False


def _png_yaz(yol: Path, satirlar: list[bytes], w: int, h: int, pad: int = 16):
    """8-bit gri tonlamalı PNG yazar (beyaz kenar boşluğuyla Tesseract için)."""
    bw = w + 2 * pad
    bh = h + 2 * pad
    beyaz_satir = b"\xff" * bw
    kenar = b"\xff" * pad
    ham = bytearray()
    for _ in range(pad):
        ham.append(0)
        ham.extend(beyaz_satir)
    for r in satirlar:
        ham.append(0)
        ham.extend(kenar)
        ham.extend(r)
        ham.extend(kenar)
    for _ in range(pad):
        ham.append(0)
        ham.extend(beyaz_satir)

    def parca(etiket: bytes, veri: bytes) -> bytes:
        return struct.pack(">I", len(veri)) + etiket + veri + struct.pack(">I", zlib.crc32(etiket + veri) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", bw, bh, 8, 0, 0, 0, 0)
    yol.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + parca(b"IHDR", ihdr)
        + parca(b"IDAT", zlib.compress(bytes(ham), 1))
        + parca(b"IEND", b"")
    )


def _rle_coz(rle: bytes, w: int, h: int, lut: bytes) -> list[bytes]:
    """PGS RLE sıkıştırmasını gri tonlamalı piksel satırlarına açar."""
    satirlar = []
    i, n = 0, len(rle)
    satir = bytearray()
    beyaz = b"\xff"
    while i < n and len(satirlar) < h:
        b = rle[i]
        i += 1
        if b:
            satir.append(lut[b])
        else:
            if i >= n:
                break
            f = rle[i]
            i += 1
            if f == 0:
                if len(satir) < w:
                    satir.extend(beyaz * (w - len(satir)))
                satirlar.append(bytes(satir[:w]))
                satir = bytearray()
            else:
                mod = f & 0xC0
                adet = f & 0x3F
                if mod == 0x00:
                    renk = lut[0]
                elif mod == 0x40:
                    if i >= n:
                        break
                    adet = (adet << 8) | rle[i]
                    i += 1
                    renk = lut[0]
                elif mod == 0x80:
                    if i >= n:
                        break
                    renk = lut[rle[i]]
                    i += 1
                else:
                    if i + 1 >= n:
                        break
                    adet = (adet << 8) | rle[i]
                    renk = lut[rle[i + 1]]
                    i += 2
                satir.extend(bytes([renk]) * adet)
    while len(satirlar) < h:
        if satir:
            if len(satir) < w:
                satir.extend(beyaz * (w - len(satir)))
            satirlar.append(bytes(satir[:w]))
            satir = bytearray()
        else:
            satirlar.append(beyaz * w)
    return satirlar


def sup_oku(sup_yolu: Path) -> list[tuple[float, float, list[tuple[str, int, int, bytes, bytes, tuple | None]]]]:
    """PGS .sup dosyasını [(baslangic, bitis, [nesne_kaydi, ...]), ...] olarak çözer."""
    veri = sup_yolu.read_bytes()
    pos, n = 0, len(veri)
    paletler: dict[int, bytes] = {}
    nesneler: dict[int, list] = {}
    aktif_pcs = None
    olaylar: list[tuple[float, list]] = []

    while pos + 13 <= n:
        if veri[pos:pos + 2] != b"PG":
            sonraki = veri.find(b"PG", pos + 1)
            if sonraki < 0:
                break
            pos = sonraki
            continue
        pts, _dts, tur, boyut = struct.unpack(">IIBH", veri[pos + 2:pos + 13])
        p = veri[pos + 13:pos + 13 + boyut]
        pos += 13 + boyut

        if tur == 0x16 and len(p) >= 11:                     # PCS
            durum, pal_id, sayi = p[7], p[9], p[10]
            if durum == 0x80:                                # Epoch Start
                paletler.clear()
                nesneler.clear()
            off = 11
            parcalar = []
            for _ in range(sayi):
                if off + 8 > len(p):
                    break
                oid, _wid, kirp_bayrak, x, y = struct.unpack(">HBBHH", p[off:off + 8])
                off += 8
                kirp = None
                if kirp_bayrak & 0x80 and off + 8 <= len(p):
                    kirp = struct.unpack(">HHHH", p[off:off + 8])
                    off += 8
                parcalar.append((y, x, oid, kirp))
            parcalar.sort()                                  # yukarıdan aşağıya sırayla
            aktif_pcs = (pts / 90000.0, pal_id, parcalar)
        elif tur == 0x14 and len(p) >= 2:                    # PDS: parlak yazı -> siyah, kontur/arka plan -> beyaz
            pid = p[0]
            lut = bytearray(b"\xff" * 256)
            for j in range(2, len(p) - 4, 5):
                eid, y, _cr, _cb, a = p[j:j + 5]
                norm = max(0.0, min(1.0, (y - 16) / 219.0)) * (a / 255.0)
                lut[eid] = int(round(255 * (1.0 - norm)))
            paletler[pid] = bytes(lut)
        elif tur == 0x15 and len(p) >= 4:                    # ODS
            oid = struct.unpack(">H", p[0:2])[0]
            sira = p[3]
            if sira & 0x80 and len(p) >= 11:
                w, h = struct.unpack(">HH", p[7:11])
                nesneler[oid] = [w, h, bytearray(p[11:])]
            elif oid in nesneler:
                nesneler[oid][2].extend(p[4:])
        elif tur == 0x80 and aktif_pcs is not None:          # END
            t, pal_id, parcalar = aktif_pcs
            lut = paletler.get(pal_id)
            goruntuler = []
            if lut:
                for _y, _x, oid, kirp in parcalar:
                    if oid in nesneler:
                        w, h, rle = nesneler[oid]
                        rle_b = bytes(rle)
                        ozet = hashlib.md5(struct.pack(">HH", w, h) + rle_b + lut + repr(kirp).encode()).hexdigest()
                        goruntuler.append((ozet, w, h, rle_b, lut, kirp))
            olaylar.append((t, goruntuler))
            aktif_pcs = None

    araliklar = []
    for idx, (t, goruntuler) in enumerate(olaylar):
        if not goruntuler:
            continue
        bitis = olaylar[idx + 1][0] if idx + 1 < len(olaylar) else t + 4.0
        if bitis <= t:
            bitis = t + 0.5
        araliklar.append((t, bitis, goruntuler))
    return araliklar


def _ocr_metin_duzelt(metin: str) -> str:
    """Sans-serif anime altyazılarındaki yaygın küçük OCR hatalarını düzeltir."""
    satirlar = []
    for s in metin.replace("\r", "").splitlines():
        s = re.sub(r"[ \t]+", " ", s).strip()
        if not s:
            continue
        s = re.sub(r"(?<!\w)\|(?!\w)", "I", s)               # tek başına | -> I
        s = re.sub(r"(?<!\w)\|(?=['a-z])", "I", s)           # |'m, |'ll, |f -> I'm, I'll, If
        satirlar.append(s)
    return "\n".join(satirlar)


def _tek_ocr(png: Path, dil: str) -> str:
    ortam = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    r = subprocess.run(
        ["tesseract", str(png), "stdout", "-l", dil, "--oem", "1", "--psm", "6"],
        capture_output=True, text=True, env=ortam, timeout=30,
    )
    if r.returncode != 0:
        return ""
    return _ocr_metin_duzelt(r.stdout)


def sup_ocr(sup_yolu: Path, dil: str = "eng", isci: int = 4) -> list[list]:
    """PGS .sup dosyasını [[baslangic, bitis, metin], ...] listesine çevirir."""
    araliklar = sup_oku(sup_yolu)
    if not araliklar:
        return []

    essiz: dict[str, tuple[int, int, bytes, bytes, tuple | None]] = {}
    for _b, _s, goruntuler in araliklar:
        for ozet, w, h, rle_b, lut, kirp in goruntuler:
            essiz.setdefault(ozet, (w, h, rle_b, lut, kirp))

    metinler: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_yol = Path(tmp)
        gorevler = []
        for idx, (ozet, (w, h, rle_b, lut, kirp)) in enumerate(essiz.items()):
            satirlar = _rle_coz(rle_b, w, h, lut)
            if kirp:
                cx, cy, cw, ch = kirp
                satirlar = [r[cx:cx + cw] for r in satirlar[cy:cy + ch]]
                w, h = cw, ch
            if w <= 0 or h <= 0:
                metinler[ozet] = ""
                continue
            png = tmp_yol / f"f_{idx:05d}.png"
            _png_yaz(png, satirlar, w, h)
            gorevler.append((ozet, png))

        with ThreadPoolExecutor(max_workers=max(1, isci)) as havuz:
            for ozet, sonuc in zip((o for o, _ in gorevler), havuz.map(lambda g: _tek_ocr(g[1], dil), gorevler)):
                metinler[ozet] = sonuc

    sonuclar = []
    for bas, bit, goruntuler in araliklar:
        parcalar = [metinler.get(ozet, "") for ozet, *_ in goruntuler]
        yazi = "\n".join(p for p in parcalar if p)
        if yazi:
            sonuclar.append([bas, bit, yazi])
    return sonuclar
