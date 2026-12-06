// Cihazlar arası izleme geçmişi & favori yedekleme / aktarma penceresi
import { exportAll, importAll } from "./kayit.js";
import { $, saveBlob } from "./yardimci.js";

function encodeCode(obj) {
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  let bin = "";
  bytes.forEach(b => { bin += String.fromCharCode(b); });
  return "MA1:" + btoa(bin);
}

function decodeInput(raw) {
  const s = raw.trim();
  if (!s) throw new Error("Lütfen bir aktarım kodu veya JSON yapıştır.");
  if (s.startsWith("MA1:")) {
    const bin = atob(s.slice(4));
    const bytes = Uint8Array.from(bin, c => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  }
  return JSON.parse(s);
}

export function initAktarim(onImported) {
  const modal = $("syncModal");
  const status = $("syncStatus");
  const text = $("syncText");
  if (!modal) return;

  const setMsg = (m, err = false) => {
    status.textContent = m;
    status.style.color = err ? "var(--accent)" : "var(--ok)";
  };

  $("syncBtn").onclick = () => {
    status.textContent = "";
    text.value = "";
    if (modal.showModal) modal.showModal();
    else modal.setAttribute("open", "");
  };
  $("syncClose").onclick = () => (modal.close ? modal.close() : modal.removeAttribute("open"));
  modal.addEventListener("click", e => { if (e.target === modal && modal.close) modal.close(); });

  $("syncDownload").onclick = () => {
    const payload = exportAll();
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    saveBlob(blob, "mes-anime-yedek.json");
    setMsg(`✓ ${Object.keys(payload.data).length} kayıt indirildi.`);
  };

  $("syncCopy").onclick = async () => {
    const payload = exportAll();
    const code = encodeCode(payload);
    text.value = code;
    try {
      await navigator.clipboard.writeText(code);
      setMsg(`✓ Aktarım kodu kopyalandı (${Object.keys(payload.data).length} kayıt).`);
    } catch {
      text.select();
      setMsg("Kod kutuya yazıldı, elle kopyalayabilirsin.");
    }
  };

  $("syncFile").onchange = async e => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const n = importAll(decodeInput(await file.text()));
      setMsg(`✓ ${n} kayıt yüklendi!`);
      onImported && onImported();
    } catch (err) {
      setMsg(err.message || "Dosya okunamadı.", true);
    }
  };

  $("syncImport").onclick = () => {
    try {
      const n = importAll(decodeInput(text.value));
      setMsg(`✓ ${n} kayıt içe aktarıldı!`);
      onImported && onImported();
    } catch (err) {
      setMsg(err.message || "Geçersiz kod veya JSON.", true);
    }
  };
}
