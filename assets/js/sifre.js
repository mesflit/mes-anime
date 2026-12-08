// Günlük şifre ve video şifre anahtarı.
//
// Sayfada video anahtarı açık durmaz. deploy.yml (araclar/kilit.py) anahtarı günün şifresiyle
// kilitleyip <script id="kilit" type="application/json"> içine yazar:
//   kilit anahtarı = PBKDF2-SHA256(şifre, tuz, tur) -> AES-256-GCM(VIDEO_SECRET_KEY, ek veri = "mes-anime/kilit/v1/<gün>")
// Şifre doğruysa GCM çözer, yanlışsa çözemez: şifre hiçbir yerde "karşılaştırılmaz", yanlış şifre
// hakkında ipucu da yoktur. Video anahtarı = SHA-256(VIDEO_SECRET_KEY)'in ilk 16 baytı. Bu türetmeyi
// değiştirme: araclar/video.py ve video depolarındaki resize.py aynı şeyi yapar.
//
// Oturum: doğru şifreden sonra o günün kilit anahtarı (şifrenin kendisi değil) bu tarayıcıda saklanır.
// Türkiye tarihi değişince saklanan anahtar silinir ve yeni günün şifresi sorulur.
/* global Hls */
import { durum } from "./durum.js";
import { $, sleep } from "./yardimci.js";

const OTURUM = "ma:kilit";
const TR_FARK = 3 * 60 * 60 * 1000;            // Türkiye: UTC+3 (araclar/kilit.py ile aynı)
const enc = new TextEncoder();
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const b64e = b => btoa(String.fromCharCode(...new Uint8Array(b)));
const bugun = () => new Date(Date.now() + TR_FARK).toISOString().slice(0, 10);
export const normallestir = s => s.replace(/[\s-]/g, "").toUpperCase();

function kilitVerisi() {
  const el = $("kilit");
  const metin = el ? el.textContent.trim() : "";
  if (metin === "__SITE_KILIDI__") {
    // Yerel geliştirme: yayın adımı çalışmamış sayfa. Sadece kendi bilgisayarında şifresiz açılır;
    // test videoları VIDEO_SECRET_KEY=__VIDEO_SECRET_KEY__ ile kodlanır (AGENTS.md "Test").
    return ["localhost", "127.0.0.1"].includes(location.hostname) ? "yerel" : null;
  }
  try { return JSON.parse(metin); } catch { return null; }
}

async function videoAnahtari(gizli) {
  const hash = await crypto.subtle.digest("SHA-256", enc.encode(gizli));
  return hash.slice(0, 16);
}

async function kayitCoz(kayit, anahtar) {
  const duz = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: b64(kayit.iv), additionalData: enc.encode("mes-anime/kilit/v1/" + kayit.gun) },
    anahtar, b64(kayit.veri));
  return new TextDecoder().decode(duz);
}

async function kilitAnahtari(sifre, kayit, tur) {
  const temel = await crypto.subtle.importKey("raw", enc.encode(normallestir(sifre)), "PBKDF2", false, ["deriveBits"]);
  const bitler = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: b64(kayit.tuz), iterations: tur }, temel, 256);
  return bitler;                                // 32 bayt; oturumda saklamak için ham hali
}

const aesGcm = ham => crypto.subtle.importKey("raw", ham, "AES-GCM", false, ["decrypt"]);

// Saklanan oturumla aç: aynı gün ve aynı kayıt (tuz) olmalı
async function oturumlaAc(kilit) {
  let o;
  try { o = JSON.parse(localStorage.getItem(OTURUM) || "null"); } catch { o = null; }
  if (!o) return null;
  const kayit = kilit.kayitlar.find(k => k.gun === o.gun && k.tuz === o.tuz);
  if (o.gun !== bugun() || !kayit) { localStorage.removeItem(OTURUM); return null; }
  try { return await kayitCoz(kayit, await aesGcm(b64(o.anahtar))); }
  catch { localStorage.removeItem(OTURUM); return null; }
}

// Şifreyle aç: önce bugünün kaydı, sonra diğerleri (saat farkı / gece yayını gecikmesi için)
async function sifreyleAc(kilit, sifre) {
  const bg = bugun();
  const sirali = [...kilit.kayitlar].sort((a, b) => (b.gun === bg) - (a.gun === bg));
  for (const kayit of sirali) {
    const ham = await kilitAnahtari(sifre, kayit, kilit.tur);
    try {
      const gizli = await kayitCoz(kayit, await aesGcm(ham));
      if (kayit.gun === bg) localStorage.setItem(OTURUM, JSON.stringify({ gun: kayit.gun, tuz: kayit.tuz, anahtar: b64e(ham) }));
      return gizli;
    } catch { /* yanlış şifre ya da başka günün kaydı */ }
  }
  return null;
}

function ekranGoster(kilit) {
  return new Promise(resolve => {
    const ekran = $("kilitEkrani"), form = $("kilitForm"), girdi = $("kilitSifre"),
      dugme = $("kilitGir"), bilgi = $("kilitBilgi");
    ekran.hidden = false;
    girdi.focus();
    let hatali = 0;
    form.onsubmit = async e => {
      e.preventDefault();
      const sifre = girdi.value;
      if (normallestir(sifre).length < 4) { bilgi.textContent = "Şifreyi yaz."; return; }
      dugme.disabled = girdi.disabled = true;
      bilgi.textContent = "Kontrol ediliyor...";
      const gizli = await sifreyleAc(kilit, sifre);
      if (gizli) {
        girdi.value = "";
        ekran.hidden = true;
        resolve(gizli);
        return;
      }
      // Yanlış: her denemede bekleme ikiye katlanır (en fazla 30 sn)
      hatali++;
      const bekle = Math.min(30, 2 ** (hatali - 1));
      bilgi.textContent = `Şifre yanlış. ${bekle} sn sonra tekrar dene.`;
      await sleep(bekle * 1000);
      bilgi.textContent = "Şifre yanlış.";
      dugme.disabled = girdi.disabled = false;
      girdi.select();
    };
  });
}

// Sayfa açılışı: anahtar hazır olunca döner (şifre gerekiyorsa kilit ekranını gösterir)
export async function initKey() {
  const kilit = kilitVerisi();
  let gizli;
  if (kilit === "yerel") gizli = "__VIDEO_SECRET_KEY__";
  else if (!kilit || kilit.v !== 1 || !Array.isArray(kilit.kayitlar) || !kilit.kayitlar.length) {
    $("kilitEkrani").hidden = false;
    $("kilitForm").hidden = true;
    $("kilitBilgi").textContent = "Site kilidi okunamadı. Sayfayı yenile.";
    return new Promise(() => {});              // asla açılmaz
  } else {
    gizli = await oturumlaAc(kilit) || await ekranGoster(kilit);
  }
  durum.aesKey = await videoAnahtari(gizli);
  document.documentElement.classList.remove("kilitli");
  gunDonumunuIzle();
}

// Sayfa açıkken gün dönerse (veya sekme ertesi gün açılırsa) oturumu kapat
function gunDonumunuIzle() {
  const gun = bugun();
  const kontrol = () => { if (bugun() !== gun) kilitle(); };
  setInterval(kontrol, 60 * 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) kontrol(); });
}

export function kilitle() {
  localStorage.removeItem(OTURUM);
  durum.aesKey = null;
  location.reload();
}

// hls.js özel yükleyici: oynatma listesindeki "enc.key" isteğini ağa çıkmadan bellekten verir
export const KeyInterceptLoader = window.Hls ? class extends Hls.DefaultConfig.loader {
  load(context, config, callbacks) {
    if (context.url && /enc\.key(\?|$)/.test(context.url)) {
      const now = performance.now();
      const stats = this.stats || {};
      Object.assign(stats, { loaded: 16, total: 16, trequest: now, tfirst: now, tload: now,
        loading: { start: now, first: now, end: now }, parsing: { start: now, end: now } });
      setTimeout(() => callbacks.onSuccess({ url: context.url, data: durum.aesKey.slice(0) }, stats, context, null), 0);
      return;
    }
    super.load(context, config, callbacks);
  }
} : null;
