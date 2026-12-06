// Ana sayfa: anime kartları, arama, kategori/favori filtreleri, "İzlemeye Devam Et"
import { SITE_ADI } from "./ayarlar.js";
import { durum } from "./durum.js";
import { go } from "./gezinme.js";
import { getFavs, getProg, isFav, pct, store, toggleFav } from "./kayit.js";
import { teardown } from "./oynatici.js";
import { hasTr, seasonOf } from "./veri.js";
import { $, esc } from "./yardimci.js";

let activeFilter = "all"; // "all" | "fav" | kategori/tür adı

const sonIndex = a => Math.max(0, a.episodes.findIndex(e => e.id === store.get("last:" + a.id, null)));
const arkaPlan = url => url ? `style="background-image:url('${esc(url)}')"` : "";

export function showHome() {
  teardown();
  durum.current = null;
  document.title = SITE_ADI;
  $("watchView").classList.add("hidden");
  $("homeView").classList.remove("hidden");
  renderHome();
}

function renderChips() {
  const box = $("filterChips");
  if (!box) return;
  box.innerHTML = "";
  if (!durum.animeler.length) return;
  const favCount = getFavs().filter(id => durum.animeler.some(a => a.id === id)).length;
  const cats = [...new Set(durum.animeler.flatMap(a => a.genres || [a.category]).filter(Boolean))];
  if (activeFilter !== "all" && activeFilter !== "fav" && !cats.includes(activeFilter)) activeFilter = "all";

  const items = [
    { key: "all", label: "Tümü" },
    { key: "fav", label: favCount ? `★ Favorilerim (${favCount})` : "★ Favorilerim" },
    ...cats.map(c => ({ key: c, label: c })),
  ];
  items.forEach(({ key, label }) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip" + (activeFilter === key ? " active" : "");
    b.textContent = label;
    b.setAttribute("aria-pressed", String(activeFilter === key));
    b.onclick = () => { activeFilter = key; renderHome(); };
    box.appendChild(b);
  });
}

export function renderHome() {
  const q = $("search").value.toLocaleLowerCase("tr").trim();
  const grid = $("animeGrid"), bos = $("emptyState");
  grid.innerHTML = "";

  // Yükleniyor / hata durumları
  if (durum.yukleniyor) {
    bos.innerHTML = `<div class="spinner" aria-hidden="true"></div>Animeler yükleniyor...`;
    bos.classList.remove("hidden");
    $("continueRow").classList.add("hidden");
    return;
  }
  if (durum.hata) {
    bos.innerHTML = `${esc(durum.hata)}<br><button class="btn" onclick="location.reload()">Tekrar dene</button>`;
    bos.classList.remove("hidden");
    return;
  }

  renderChips();

  const list = durum.animeler.filter(a => {
    if (activeFilter === "fav" && !isFav(a.id)) return false;
    if (activeFilter !== "all" && activeFilter !== "fav") {
      const genres = a.genres || [a.category];
      if (!genres.includes(activeFilter) && a.category !== activeFilter) return false;
    }
    if (!q) return true;
    const text = [a.title, a.category, ...(a.genres || [])].join(" ").toLocaleLowerCase("tr");
    return text.includes(q);
  });

  bos.textContent = !durum.animeler.length
    ? "Henüz anime eklenmemiş."
    : activeFilter === "fav"
      ? "Henüz favori anime eklemedin. Kartlardaki ☆ simgesine dokunarak ekleyebilirsin."
      : "Sonuç bulunamadı.";
  bos.classList.toggle("hidden", list.length > 0);

  list.forEach(anime => {
    const card = document.createElement("div");
    card.className = "card";
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", `${anime.title}, ${anime.episodes.length} bölüm`);
    const open = () => go(anime, sonIndex(anime));
    card.onclick = open;
    card.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };

    const seasons = new Set(anime.episodes.map(seasonOf)).size;
    const fav = isFav(anime.id);
    card.innerHTML = `
      <div class="poster" ${arkaPlan(anime.poster)}>
        ${anime.poster ? "" : esc(anime.title)}
        <button class="card-act fav-act${fav ? " on" : ""}" type="button" title="${fav ? "Favorilerden çıkar" : "Favorilere ekle"}" aria-label="${fav ? "Favorilerden çıkar" : "Favorilere ekle"}">${fav ? "★" : "☆"}</button>
        ${anime.score ? `<span class="badge score">★ ${esc(anime.score)}</span>` : ""}
        ${hasTr(anime) ? `<span class="badge tr">TR Altyazı</span>` : ""}
        <span class="badge">${anime.episodes.length} Bölüm</span>
      </div>
      <div class="card-body">
        <div class="card-title">${esc(anime.title)}</div>
        <div class="card-meta">${esc(anime.category || "Anime")}${anime.year ? ` · ${esc(anime.year)}` : ""}${seasons > 1 ? ` · ${seasons} Sezon` : ""}</div>
      </div>`;
    card.querySelector(".fav-act").onclick = e => {
      e.stopPropagation();
      toggleFav(anime.id);
      renderHome();
    };
    grid.appendChild(card);
  });
  renderContinue(q);
}

function renderContinue(q) {
  const items = [];
  durum.animeler.forEach(a => {
    const lastId = store.get("last:" + a.id, null);
    const idx = a.episodes.findIndex(e => e.id === lastId);
    if (idx < 0) return;
    const p = getProg(a, a.episodes[idx]);
    items.push({ a, idx, p, at: (p && p.at) || 0 });
  });
  items.sort((x, y) => y.at - x.at);
  const grid = $("continueGrid");
  grid.innerHTML = "";
  $("continueRow").classList.toggle("hidden", !items.length || !!q);
  items.forEach(({ a, idx, p }) => {
    const ep = a.episodes[idx];
    const card = document.createElement("div");
    card.className = "card";
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", `Devam et: ${a.title}, ${ep.title}`);
    const open = () => go(a, idx);
    card.onclick = open;
    card.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };

    card.innerHTML = `
      <div class="poster wide" ${arkaPlan(a.poster)}>
        <button class="card-act rm-act" type="button" title="İzlemeye Devam Et'ten kaldır" aria-label="İzlemeye Devam Et'ten kaldır">✕</button>
        <span class="badge">▶ Devam</span>
      </div>
      <div class="bar"><i style="width:${pct(p)}%"></i></div>
      <div class="card-body">
        <div class="card-title">${esc(a.title)}</div>
        <div class="card-meta">${esc(ep.title)}</div>
      </div>`;
    card.querySelector(".rm-act").onclick = e => {
      e.stopPropagation();
      store.del("last:" + a.id);
      renderContinue(q);
    };
    grid.appendChild(card);
  });
}
