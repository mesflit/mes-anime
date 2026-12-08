// Giriş noktası: açılış ve sayfa yönlendirme
import { initAktarim } from "./aktarim.js";
import { renderHome, showHome } from "./anasayfa.js";
import { durum } from "./durum.js";
import { onKey, openEpisode } from "./izleme.js";
import { store } from "./kayit.js";
import { initKey, kilitle } from "./sifre.js";
import { loadAnimes } from "./veri.js";
import { $ } from "./yardimci.js";

function route() {
  const [rawPath, rawQuery = ""] = location.hash.replace(/^#\/?/, "").split("?");
  const parts = rawPath.split("/").map(decodeURIComponent);
  const startTime = Math.max(0, parseInt(new URLSearchParams(rawQuery).get("t") || "0", 10) || 0);
  if (parts[0] === "izle" && parts[1]) {
    const anime = durum.animeler.find(a => a.id === parts[1]);
    if (anime && anime.episodes.length) {
      let idx = anime.episodes.findIndex(e => e.id === parts[2]);
      if (idx < 0) idx = Math.max(0, anime.episodes.findIndex(e => e.id === store.get("last:" + anime.id, null)));
      return openEpisode(anime, idx, startTime);
    }
  }
  showHome();
}

async function boot() {
  $("search").addEventListener("input", () => { if (location.hash.length > 2) location.hash = "#/"; renderHome(); });
  $("autoNext").checked = store.get("autoNext", true);
  $("autoNext").onchange = e => store.set("autoNext", e.target.checked);
  document.addEventListener("keydown", onKey);
  $("kilitleBtn").onclick = kilitle;
  initAktarim(() => {
    $("autoNext").checked = store.get("autoNext", true);
    if (durum.current) route();
    else renderHome();
  });
  showHome();                                   // "yükleniyor" göster

  const [, sonuc] = await Promise.all([initKey(), loadAnimes()]);
  durum.animeler = sonuc.animeler;
  durum.hata = sonuc.hata;
  durum.yukleniyor = false;
  window.addEventListener("hashchange", route);
  route();
}

boot();
