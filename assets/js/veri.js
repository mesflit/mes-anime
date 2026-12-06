// Anime listesi: data/depolar.txt -> her deponun mes.anime dosyası -> sitenin iç biçimi
// Çoklu depo birleştirme:
//   1) depolar.txt içinde tek satırda:  mesflit/bleach-s1 + mesflit/bleach-s2
//      veya ortak kimlikle:             bleach = mesflit/bleach-s1 + mesflit/bleach-s2
//   2) Farklı satırlardaki depoların mes.anime dosyalarında aynı "id" varsa otomatik birleşir.
import { DEPOLAR, LANG_LABELS } from "./ayarlar.js";

export const seasonOf = ep => { const m = /^s(\d+)-/i.exec(ep.id || ""); return m ? +m[1] : 1; };
export const episodeNum = ep => { const m = /ep(\d+)$/i.exec(ep.id || ""); return m ? +m[1] : null; };
export const hasTr = a => a.episodes.some(e => (e.subtitles || []).some(s => s.lang === "tr"));
const temizYol = p => p.replace(/^\/+|\/+$/g, "");

function sortEpisodes(list) {
  return [...list].sort((a, b) => {
    const sd = seasonOf(a) - seasonOf(b);
    if (sd !== 0) return sd;
    const na = episodeNum(a), nb = episodeNum(b);
    if (na !== null && nb !== null && na !== nb) return na - nb;
    return String(a.id || "").localeCompare(String(b.id || ""), "tr", { numeric: true });
  });
}

// Birden fazla depodan gelen anime nesnelerini tek animede birleştirir
export function mergeAnimes(items, forcedId = "") {
  const base = { ...items[0] };
  if (forcedId) base.id = forcedId;
  const genreSet = new Set();
  const epMap = new Map();

  items.forEach(item => {
    if (!base.title && item.title) base.title = item.title;
    if (!base.poster && item.poster) base.poster = item.poster;
    if ((!base.category || base.category === "Anime") && item.category) base.category = item.category;
    if (!base.description && item.description) base.description = item.description;
    if (!base.year && item.year) base.year = item.year;
    if (!base.score && item.score) base.score = item.score;
    (item.genres || [item.category]).filter(Boolean).forEach(g => genreSet.add(g));
    (item.episodes || []).forEach(ep => {
      if (!epMap.has(ep.id)) epMap.set(ep.id, ep);
    });
  });

  base.genres = genreSet.size ? [...genreSet] : [base.category || "Anime"];
  base.episodes = sortEpisodes([...epMap.values()]);
  return base;
}

// "mesflit/opm" veya "mesflit/opm@dal" -> { id, title, category, poster, genres, description, year, score, episodes: [...] }
export async function loadRepo(line) {
  const [repo, branch = "main"] = line.trim().split("@");
  const base = `https://raw.githubusercontent.com/${repo}/${branch}`;
  const res = await fetch(`${base}/mes.anime?t=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${repo}: mes.anime bulunamadı (${res.status})`);
  const m = await res.json();
  const url = p => !p ? "" : /^https?:\/\//.test(p) ? p : `${base}/${p.replace(/^\/+/, "")}`;
  const genres = Array.isArray(m.genres) && m.genres.length ? m.genres.filter(Boolean) : (m.category ? [m.category] : ["Anime"]);
  return {
    id: m.id || repo.split("/").pop(),
    title: m.title || repo,
    category: m.category || genres[0] || "Anime",
    genres,
    description: m.description || "",
    year: m.year || null,
    score: m.score || null,
    poster: url(m.poster),
    episodes: (m.episodes || []).filter(e => e && e.path).map(e => {
      const dir = `${base}/${temizYol(e.path)}`;
      return {
        id: e.id || temizYol(e.path).replace(/\//g, "-"),
        title: e.title || e.path,
        m3u8: `${dir}/index.m3u8`,
        bandwidth: e.bandwidth, resolution: e.resolution,
        variants: (e.variants || []).filter(v => v && v.path).map(v => ({
          name: v.name, bandwidth: v.bandwidth, resolution: v.resolution,
          m3u8: `${dir}/${temizYol(v.path)}/index.m3u8`
        })),
        subtitles: (e.subtitles || []).map(s => typeof s === "string"
          ? { lang: s, label: LANG_LABELS[s] || s.toUpperCase(), src: `${dir}/${s}.vtt` }
          : { ...s, src: url(s.src) })
      };
    })
  };
}

// Satır çözümle: "mesflit/opm", "mesflit/a + mesflit/b", "kimlik = mesflit/a + mesflit/b"
export function parseLine(line) {
  let forcedId = "";
  let rest = line;
  const eq = line.indexOf("=");
  if (eq > 0 && !line.slice(0, eq).includes("/")) {
    forcedId = line.slice(0, eq).trim();
    rest = line.slice(eq + 1).trim();
  }
  const repos = rest.split("+").map(s => s.trim()).filter(Boolean);
  return { forcedId, repos };
}

async function loadEntry(line) {
  const { forcedId, repos } = parseLine(line);
  if (!repos.length) throw new Error("Boş depo satırı");
  const results = await Promise.allSettled(repos.map(loadRepo));
  results.forEach(r => r.status === "rejected" && console.warn(r.reason));
  const ok = results.filter(r => r.status === "fulfilled").map(r => r.value);
  if (!ok.length) throw new Error(`${line}: hiçbir depo okunamadı`);
  return ok.length === 1 && !forcedId ? ok[0] : mergeAnimes(ok, forcedId);
}

// Döndürür: { animeler, hata }. Bir depo okunamazsa atlanır; hiçbiri okunamazsa hata dolu gelir.
export async function loadAnimes() {
  let lines;
  try {
    const res = await fetch(`${DEPOLAR}?t=${Date.now()}`, { cache: "no-store" });
    if (!res.ok) throw new Error(res.status);
    lines = (await res.text()).split(/\r?\n/).map(l => l.replace(/#.*/, "").trim()).filter(Boolean);
  } catch {
    return { animeler: [], hata: "Anime listesi yüklenemedi. İnternet bağlantını kontrol edip tekrar dene." };
  }
  const results = await Promise.allSettled(lines.map(loadEntry));
  results.forEach(r => r.status === "rejected" && console.warn(r.reason));
  const loaded = results.filter(r => r.status === "fulfilled").map(r => r.value);

  // Aynı "id"ye sahip ayrı satırları da sırayı koruyarak birleştir
  const byId = new Map();
  loaded.forEach(a => {
    if (byId.has(a.id)) byId.set(a.id, mergeAnimes([byId.get(a.id), a], a.id));
    else byId.set(a.id, a);
  });
  const animeler = [...byId.values()];
  const hata = lines.length && !animeler.length ? "Animeler yüklenemedi. İnternet bağlantını kontrol edip tekrar dene." : "";
  return { animeler, hata };
}
