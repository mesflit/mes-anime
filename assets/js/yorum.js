// Bölüm altı yorumları (Giscus — GitHub Discussions)
import { GISCUS } from "./ayarlar.js";
import { $ } from "./yardimci.js";

let currentTerm = "";

export function loadComments(term) {
  const mount = $("commentsMount");
  if (!mount || !GISCUS.repoId || !GISCUS.categoryId) return;
  if (currentTerm === term && mount.querySelector("iframe.giscus-frame")) return;
  currentTerm = term;

  // Zaten yüklü Giscus iframe'i varsa sayfa yeniden yüklemeden bölüm konusunu değiştir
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
