// Tarayıcıda saklanan ayarlar ve izleme ilerlemesi (localStorage, "ma:" önekli).
// Anahtar biçimlerini değiştirme: izleyicilerin ilerlemesi bunlara bağlı.
export const store = {
  get(k, d) { try { const v = localStorage.getItem("ma:" + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("ma:" + k, JSON.stringify(v)); } catch {} },
  del(k) { try { localStorage.removeItem("ma:" + k); } catch {} },
};

export const progKey = (a, e) => `p:${a.id}:${e.id}`;
export const getProg = (a, e) => store.get(progKey(a, e), null);
export const pct = p => p && p.d ? Math.min(100, Math.round(p.t / p.d * 100)) : 0;
export const isWatched = (a, e) => pct(getProg(a, e)) >= 90;

export function setWatched(a, e, done) {
  if (done) {
    const p = getProg(a, e);
    const d = (p && p.d) || 1;
    store.set(progKey(a, e), { t: d, d, at: Date.now() });
  } else {
    store.del(progKey(a, e));
  }
}

export const getFavs = () => {
  const f = store.get("favs", []);
  return Array.isArray(f) ? f : [];
};
export const isFav = id => getFavs().includes(id);
export function toggleFav(id) {
  const set = new Set(getFavs());
  if (set.has(id)) set.delete(id);
  else set.add(id);
  store.set("favs", [...set]);
  return set.has(id);
}

export function exportAll() {
  const data = {};
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && k.startsWith("ma:")) data[k] = localStorage.getItem(k);
    }
  } catch {}
  return { v: 1, exportedAt: new Date().toISOString(), data };
}

export function importAll(obj) {
  const src = obj && typeof obj.data === "object" ? obj.data : obj;
  if (!src || typeof src !== "object") throw new Error("Geçersiz yedek biçimi");
  let count = 0;
  Object.entries(src).forEach(([k, v]) => {
    if (!k.startsWith("ma:")) return;
    localStorage.setItem(k, typeof v === "string" ? v : JSON.stringify(v));
    count++;
  });
  if (!count) throw new Error("Yedekte mes-anime verisi bulunamadı");
  return count;
}
