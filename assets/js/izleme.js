// İzleme sayfası: başlık, önceki/sonraki, izlendi, paylaş, favori, bilgi kartı,
// sezon sekmeleri, bölüm arama + liste/ızgara görünümü ve Giscus yorumları
import { LANG_LABELS, SITE_ADI } from "./ayarlar.js";
import { durum } from "./durum.js";
import { episodeHash, go } from "./gezinme.js";
import { renderDl } from "./indirme.js";
import { getProg, isFav, isWatched, pct, setWatched, store, toggleFav } from "./kayit.js";
import { loadVideo } from "./oynatici.js";
import { episodeNum, seasonOf } from "./veri.js";
import { $, esc } from "./yardimci.js";
import { loadComments } from "./yorum.js";

let currentSeason = 1;
let epQuery = "";
let shareResetTimer = null;

function formatTime(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60), r = s % 60;
  return `${m}:${String(r).padStart(2, "0")}`;
}

function syncFavBtn(anime) {
  const btn = $("favBtn");
  const on = isFav(anime.id);
  btn.textContent = on ? "★ Favoride" : "☆ Favori";
  btn.classList.toggle("is-on", on);
  btn.setAttribute("aria-pressed", String(on));
}

function syncWatchedBtn(anime, ep) {
  const btn = $("watchedBtn");
  const done = isWatched(anime, ep);
  btn.textContent = done ? "✓ İzlendi" : "○ İzlendi yap";
  btn.classList.toggle("is-done", done);
  btn.setAttribute("aria-pressed", String(done));
}

function renderAnimeInfo(anime) {
  const box = $("animeInfo");
  if (!box) return;
  const hasMeta = anime.description || anime.year || anime.score || (anime.genres && anime.genres.length > 1);
  box.classList.toggle("hidden", !hasMeta);
  if (!hasMeta) { box.innerHTML = ""; return; }
  const seasons = new Set(anime.episodes.map(seasonOf)).size;
  const tags = (anime.genres || [anime.category]).filter(Boolean);
  box.innerHTML = `
    ${anime.poster ? `<img class="info-poster" src="${esc(anime.poster)}" alt="${esc(anime.title)}" loading="lazy" />` : ""}
    <div class="info-body">
      <div class="info-head">
        <h2>${esc(anime.title)}</h2>
        <div class="info-stats">
          ${anime.score ? `<span class="stat-pill score">★ ${esc(anime.score)}</span>` : ""}
          ${anime.year ? `<span class="stat-pill">${esc(anime.year)}</span>` : ""}
          <span class="stat-pill">${anime.episodes.length} Bölüm${seasons > 1 ? ` · ${seasons} Sezon` : ""}</span>
        </div>
      </div>
      ${tags.length ? `<div class="info-tags">${tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>` : ""}
      ${anime.description ? `<p class="info-desc">${esc(anime.description)}</p>` : ""}
    </div>`;
}

export function openEpisode(anime, epIndex, startTime = 0) {
  $("homeView").classList.add("hidden");
  $("watchView").classList.remove("hidden");
  durum.current = { anime, index: epIndex };
  const ep = anime.episodes[epIndex];
  store.set("last:" + anime.id, ep.id);
  document.title = `${anime.title} — ${ep.title} | ${SITE_ADI}`;
  $("watchTitle").textContent = `${anime.title} — ${ep.title}`;
  const langs = (ep.subtitles || []).map(s => s.label || LANG_LABELS[s.lang] || s.lang);
  $("watchSub").textContent = [anime.category, langs.length ? "Altyazı: " + langs.join(", ") : "Altyazı yok"].filter(Boolean).join(" · ");

  $("prevBtn").disabled = epIndex <= 0;
  $("nextBtn").disabled = epIndex >= anime.episodes.length - 1;
  $("prevBtn").onclick = () => epIndex > 0 && go(anime, epIndex - 1);
  $("nextBtn").onclick = () => epIndex < anime.episodes.length - 1 && go(anime, epIndex + 1);

  // Favori, İzlendi, Paylaş düğmeleri
  syncFavBtn(anime);
  $("favBtn").onclick = () => { toggleFav(anime.id); syncFavBtn(anime); };

  syncWatchedBtn(anime, ep);
  $("watchedBtn").onclick = () => {
    setWatched(anime, ep, !isWatched(anime, ep));
    syncWatchedBtn(anime, ep);
    renderEpisodes(anime, epIndex, currentSeason);
  };

  const shareBtn = $("shareBtn");
  clearTimeout(shareResetTimer);
  shareBtn.textContent = "🔗 Paylaş";
  shareBtn.onclick = async () => {
    const t = Math.floor(durum.player?.currentTime || 0);
    const fullUrl = location.origin + location.pathname + episodeHash(anime, epIndex, t);
    try {
      await navigator.clipboard.writeText(fullUrl);
      shareBtn.textContent = t >= 5 ? `✓ Kopyalandı (${formatTime(t)})` : "✓ Link kopyalandı";
    } catch {
      prompt("Bölüm linki:", fullUrl);
      return;
    }
    clearTimeout(shareResetTimer);
    shareResetTimer = setTimeout(() => { shareBtn.textContent = "🔗 Paylaş"; }, 2200);
  };

  // Bölüm arama ve görünüm (liste / ızgara)
  epQuery = "";
  const searchInput = $("epSearch");
  searchInput.value = "";
  searchInput.oninput = () => {
    epQuery = searchInput.value.toLocaleLowerCase("tr").trim();
    renderEpisodes(anime, epIndex, currentSeason);
  };
  const setView = mode => {
    store.set("epView", mode);
    renderEpisodes(anime, epIndex, currentSeason);
  };
  $("epViewList").onclick = () => setView("list");
  $("epViewGrid").onclick = () => setView("grid");

  currentSeason = seasonOf(ep);
  renderEpisodes(anime, epIndex, currentSeason);
  renderAnimeInfo(anime);
  renderDl();
  loadVideo(anime, ep, startTime, () => {
    syncWatchedBtn(anime, ep);
    renderEpisodes(anime, epIndex, currentSeason);
  });
  loadComments(`${anime.id}/${ep.id}`);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderEpisodes(anime, epIndex, season) {
  currentSeason = season;
  const view = store.get("epView", "list");
  $("epViewList").classList.toggle("active", view === "list");
  $("epViewGrid").classList.toggle("active", view === "grid");

  const seasons = [...new Set(anime.episodes.map(seasonOf))].sort((a, b) => a - b);
  const tabs = $("seasonTabs");
  tabs.innerHTML = "";
  tabs.classList.toggle("hidden", seasons.length < 2);
  seasons.forEach(s => {
    const t = document.createElement("button");
    t.type = "button";
    t.className = "tab" + (s === season ? " active" : "");
    t.textContent = `${s}. Sezon`;
    t.setAttribute("aria-pressed", String(s === season));
    t.onclick = () => renderEpisodes(anime, epIndex, s);
    tabs.appendChild(t);
  });

  const list = $("epList");
  list.innerHTML = "";
  list.classList.toggle("grid-mode", view === "grid");

  let shown = 0;
  anime.episodes.forEach((e, i) => {
    if (!epQuery && seasonOf(e) !== season) return;
    if (epQuery) {
      const num = episodeNum(e);
      const hay = `${e.title} ${e.id} ${num ?? ""}`.toLocaleLowerCase("tr");
      if (!hay.includes(epQuery)) return;
    }
    shown++;
    const p = getProg(anime, e);
    const b = document.createElement("button");
    b.type = "button";
    b.className = "ep-item" + (i === epIndex ? " active" : "") + (pct(p) >= 90 ? " done" : "");
    if (i === epIndex) b.setAttribute("aria-current", "true");
    if (view === "grid") {
      const num = episodeNum(e);
      b.title = e.title;
      b.innerHTML = `<span>${esc(num !== null ? num : i + 1)}</span>${pct(p) ? `<div class="bar"><i style="width:${pct(p)}%"></i></div>` : ""}`;
    } else {
      const tr = (e.subtitles || []).some(s => s.lang === "tr");
      b.innerHTML = `${esc(e.title)}${tr ? "<small>TR</small>" : ""}${pct(p) ? `<div class="bar"><i style="width:${pct(p)}%"></i></div>` : ""}`;
    }
    b.onclick = () => go(anime, i);
    list.appendChild(b);
    if (i === epIndex && !epQuery) setTimeout(() => b.scrollIntoView({ block: "nearest" }), 0);
  });

  if (!shown) {
    const empty = document.createElement("div");
    empty.className = "ep-empty";
    empty.textContent = "Eşleşen bölüm yok.";
    list.appendChild(empty);
  }
}

// Kısayollar: Shift+N sonraki, Shift+P önceki (oynatıcı kısayolları Plyr'da)
export function onKey(e) {
  if (!durum.current || /input|textarea/i.test(e.target.tagName)) return;
  if (e.shiftKey && e.key === "N") $("nextBtn").click();
  if (e.shiftKey && e.key === "P") $("prevBtn").click();
}
