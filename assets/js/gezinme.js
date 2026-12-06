// Sayfa adresleri: #/ (ana sayfa), #/izle/<anime>/<bölüm>[?t=123]
export const episodeHash = (anime, idx, sec = 0) => {
  const base = `#/izle/${encodeURIComponent(anime.id)}/${encodeURIComponent(anime.episodes[idx].id)}`;
  const t = Math.floor(sec || 0);
  return t >= 5 ? `${base}?t=${t}` : base;
};

export const go = (anime, idx, sec = 0) => {
  location.hash = episodeHash(anime, idx, sec);
};
