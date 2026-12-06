// Bölüm altı yorumları (Giscus — GitHub Discussions)
// Varsayılan olarak kapalıdır (istek üzerine yüklenir) ve açıldığında sabit yükseklikte kaydırılır.
import { GISCUS } from "./ayarlar.js";
import { $ } from "./yardimci.js";

let activeTerm = "";
let loadedTerm = "";
let isOpen = false;
let isExpanded = false;
let bound = false;

function mountGiscus(term) {
  const mount = $("commentsMount");
  if (!mount || !GISCUS.repoId || !GISCUS.categoryId) return;
  if (loadedTerm === term && mount.querySelector("iframe.giscus-frame")) return;
  loadedTerm = term;

  const iframe = mount.querySelector("iframe.giscus-frame");
  if (iframe && iframe.contentWindow) {
    iframe.contentWindow.postMessage(
      { giscus: { setConfig: { term } } },
      "https://giscus.app"
    );
    return;
  }

  mount.innerHTML = "";
  const s = document.createElement("script");
  s.src = "https://giscus.app/client.js";
  s.async = true;
  s.crossOrigin = "anonymous";
  s.setAttribute("data-repo", GISCUS.repo);
  s.setAttribute("data-repo-id", GISCUS.repoId);
  s.setAttribute("data-category", GISCUS.category);
  s.setAttribute("data-category-id", GISCUS.categoryId);
  s.setAttribute("data-mapping", "specific");
  s.setAttribute("data-term", term);
  s.setAttribute("data-strict", "0");
  s.setAttribute("data-reactions-enabled", "1");
  s.setAttribute("data-emit-metadata", "0");
  s.setAttribute("data-input-position", "top");
  s.setAttribute("data-theme", "dark_dimmed");
  s.setAttribute("data-lang", "tr");
  s.setAttribute("data-loading", "lazy");
  mount.appendChild(s);
}

function syncUi() {
  const body = $("commentsBody");
  const toggle = $("commentsToggle");
  const expand = $("commentsExpand");
  if (!body || !toggle || !expand) return;
  body.classList.toggle("hidden", !isOpen);
  body.classList.toggle("expanded", isExpanded);
  toggle.textContent = isOpen ? "Gizle ▲" : "Yorumları Göster ▼";
  toggle.setAttribute("aria-expanded", String(isOpen));
  expand.classList.toggle("hidden", !isOpen);
  expand.textContent = isExpanded ? "⤡ Daralt" : "⤢ Genişlet";
}

function bindControls() {
  if (bound) return;
  bound = true;
  const toggle = $("commentsToggle");
  const expand = $("commentsExpand");
  if (toggle) {
    toggle.onclick = () => {
      isOpen = !isOpen;
      syncUi();
      if (isOpen && activeTerm) mountGiscus(activeTerm);
    };
  }
  if (expand) {
    expand.onclick = () => {
      isExpanded = !isExpanded;
      syncUi();
    };
  }
}

export function loadComments(term) {
  bindControls();
  activeTerm = term;
  // Bölüm değiştiğinde kutu zaten açıksa yeni bölümün yorumlarına geçir; kapalıysa yükleme
  syncUi();
  if (isOpen) mountGiscus(activeTerm);
}
