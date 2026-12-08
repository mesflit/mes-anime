# AGENTS.md — mes-anime

Bu dosya bu depoda çalışan yapay zekâ ajanları (Claude, Codex vb.) içindir. İnsanlar için: README.md.

## Proje özeti

GitHub Pages'te yayınlanan, AES-128 şifreli HLS videoları oynatan statik anime sitesi.
Site derleme adımı olmayan statik bir sayfadır: `index.html` iskelet, `assets/css/*.css`, `assets/js/*.js` (tarayıcının ES modülleri). Videolar ayrı, herkese açık depolardadır
(ör. `mesflit/opm`); site her deponun kökündeki `mes.anime` dosyasını çalışma anında
`raw.githubusercontent.com`'dan okur. Hangi depoların okunacağı `data/depolar.txt`'dedir.

Kullanıcı Türkçe konuşur; arayüz metinleri, betik çıktıları, commit mesajları ve belgeler
Türkçedir. Kullanıcı genelde telefondan (Termux) çalışır.

## Veri akışı

    data/depolar.txt ──> (her satır) https://raw.githubusercontent.com/<sahip>/<depo>/<dal>/mes.anime
                                         │
                                         ├─ poster    -> <base>/poster.jpg
                                         └─ episodes  -> <base>/<path>/index.m3u8, <base>/<path>/<dil>.vtt

`assets/js/veri.js` içindeki `loadRepo()` `mes.anime`'yi sitenin iç biçimine çevirir:
`{id, title, category, poster, episodes: [{id, title, m3u8, subtitles: [{lang, label, src}]}]}`.
Sitenin geri kalanı yalnızca bu iç biçimi bilir.

## Değişmezler (bozma)

- **Kimlikler kalıcıdır.** Anime `id` = depo adı (veya `mes.anime` içindeki `id`), bölüm
  `id` = `path`'teki `/` yerine `-` (`s1/ep1` -> `s1-ep1`). `localStorage` anahtarları
  (`ma:p:<anime>:<bölüm>`, `ma:last:<anime>`, `ma:subLang`, `ma:autoNext`) ve paylaşılan
  linkler (`#/izle/<anime>/<bölüm>`) bunlara bağlıdır. Biçimi değiştirme.
- **Sezon** bölüm kimliğinin `^s(\d+)-` kısmından okunur (`seasonOf`). Klasör düzeni `sN/epM`.
- **Şifreleme:** anahtar = `SHA-256(VIDEO_SECRET_KEY)[:16]`. `araclar/video.py` (`aes_anahtari`)
  ve `assets/js/sifre.js` (`initKey`) aynı türetmeyi yapmalı. `index.m3u8` içindeki `URI="enc.key"`
  isteğini `KeyInterceptLoader` ağa çıkmadan karşılar; indirme (`downloadEpisode`) aynı
  `durum.aesKey` ile WebCrypto AES-CBC çözer. Bunlardan biri değişirse tüm mevcut bölümler
  oynatılamaz/indirilemez.
- **Günlük şifre (araclar/kilit.py <-> assets/js/sifre.js <-> Android):** sayfada video anahtarı açık
  DURMAZ. `deploy.yml` (push + her gece 00:05 TR) `index.html`'deki
  `<script id="kilit" type="application/json">__SITE_KILIDI__</script>` yer tutucusuna bugünün ve yarının
  kaydını yazar: şifre = HMAC(SITE_SIFRE_ANAHTARI, gün) -> 16 karakter, PBKDF2-SHA256 600k + AES-256-GCM,
  ek veri `mes-anime/kilit/v1/<gün>`, gün = Türkiye tarihi (UTC+3). Etiketleri, alfabeyi, turu ve satırın
  biçimini değiştirme; değişirse üç tarafı da birlikte değiştir. Gizli değerleri asla depoya, sayfaya,
  loglara veya komut satırı argümanına yazma (`gh secret set` değeri stdin'den alır). Secret eksikse yayın
  başarısız olmalı (korumasız site yayınlanmaz). Kullanıcının istediği: şifre sadece kendisinde, `mes.py sifre`
  ile cihazda hesaplanır; e-posta/bot ile gönderilmez.
- `mes.anime` biçimi: README'deki tabloya bak. Betikler var olan `title` ve bilinmeyen
  alanları korur; bunu bozma (kullanıcı başlıkları elle düzenler).
- Plyr'a `quality: undefined` VERME (varsayılanı siler, oynatıcı çöker); seçenek yoksa anahtarı hiç koyma.
- Kalite: `variants` (video deposundaki `resize.py` yazar) varsa site (`oynatici.js`) `masterPlaylist()` ile blob: master
  playlist üretir; Plyr `quality` (forced) menüsü `hls.currentLevel`'i değiştirir, seçim `ma:quality`.
  Orijinal `index.m3u8` ve parçaları asla değiştirme; kopyalar sadece `<bölüm>/<N>p/` altındadır.
- `araclar/katalog.py` (`yaz`) her bölümü tek satıra yazar (okunabilir diff için). Biçim JSON kalmalı.

## Dosyalar

| Dosya | Görev |
|---|---|
| `index.html` | Sayfa iskeleti, meta/OG/simge/manifest bağlantıları, `kilit` (günün şifresiyle kilitli anahtar), kilit ekranı, hls.js 1.5.17 + Plyr 3.7.8 (jsDelivr, klasik script), `assets/js/uygulama.js` (module) |
| `assets/js/*.js` | ES modülleri, döngüsel import yok. `durum.js` paylaşılan durum (`window.mesAnime`), `uygulama.js` giriş + `route()` (`?t=` saniyeli link destekli), `veri.js`, `anasayfa.js` (filtre çipleri, favoriler, devam etten kaldırma), `izleme.js` (bölüm arama/ızgara, izlendi, paylaş, bilgi kartı), `oynatici.js` (hls/Plyr/kalite, 5 sn geri sayım, mobil çift dokunma), `indirme.js` (mux.js 7.0.3 gerekince), `yorum.js` (Giscus), `aktarim.js` (dışa/içe aktar), `sifre.js` (günlük şifre ekranı + video anahtarı), `kayit.js`, `gezinme.js`, `yardimci.js`, `ayarlar.js`. Hash tabanlı yönlendirme |
| `assets/css/*.css` | `temel.css` (renk değişkenleri `:root`), `anasayfa.css`, `izleme.css` |
| `assets/icons/` | `icon.svg`/`maskable.svg` kaynak; PNG/ICO/`og.jpg` bunlardan Playwright ile üretildi |
| `manifest.webmanifest`, `404.html` | Uygulama olarak yükleme; 404 (yol `/mes-anime/` sabit, `/izle/...`'yi `#/izle/...`'ye yönlendirir) |
| `data/depolar.txt` | `sahip/depo[@dal]`, `#` yorum. Sıra = ana sayfa sırası |
| `mes.py` | Tek giriş noktası (argparse): `sihirbaz`, `yeni`, `ekle`, `guncelle`, `klonla`, `altyazi`, `anahtar`, `sifre`, `kilit-kur`, `anahtar-yenile`. Sadece iş akışı; işin kendisi `araclar/`'da |
| `araclar/ayar.py` | `KULLANICI` (GH_USER, varsayılan mesflit), `KOK`, `depo_yolu()`, `calistir()`, `gizli_anahtar()` (ortam değişkeni -> `~/.mes-anime-anahtar` -> yayındaki sitenin kilidi, `~/.mes-anime-sifre` ana anahtarıyla açılır; `MES_SITE` ile adres değişir) |
| `araclar/yenile.py`, `anahtar-yenile.yml` | Video anahtarını yenileme: parçaları yeniden şifreler (aynı IV), video depolarının geçmişini sıfırlar. `hazirla` ana dala dokunmaz; `bitir` hepsi hazırsa dalları çevirir. `mes.py anahtar-yenile [--bitti]` başlatır |
| `araclar/kilit.py` | Günlük şifre: `gunluk_sifre()`, `kilitle()`, `coz()`, `yayin()` (deploy.yml çağırır) |
| `araclar/video.py` | `hls_yap()`: otomatik NVENC (`h264_nvenc`) / CPU (`libx264`) seçimi, ffprobe ile ses seçimi (jpn öncelikli), ffmpeg ile 6 sn'lik AES-128 HLS |
| `araclar/altyazi.py` | VTT `oku/yaz/temizle`, `cikar()` (gömülü TR/EN metin altyazı, CC olmayanı tercih eder; resimse .sup), `cevir()` (standart kütüphane Google Translate gtx, başarısızsa RuntimeError, sahte tr.vtt yazmaz), `hazirla()` |
| `araclar/katalog.py` | `mes.anime`: `oku/yaz/guncelle`, `bolumler()`, `sonraki_bolum()`, `anime_bilgisi_bul()` (AniList kapak/kategori), `kapak_indir()` |
| `araclar/depo.py` | `klonla()` (blob:none + sparse `!*.ts`, boş depoyu da açar), `kimlik_hazirla()`, `resize_kur()` (`araclar/sablonlar/`), `gonder()` (hedef yollu add --sparse, commit, push, sparse reapply), `olustur()` (gh), `siteye_ekle()` |
| `.github/workflows/deploy.yml` | `master`/`main` push + her gece 00:05 TR -> `index.html 404.html manifest.webmanifest assets data`'yı `_site`'a kopyalar, günün kilidini (`araclar/kilit.py yayin`), `__SURUM__`'u (commit sha) `index.html`'e, `?v=` sürümünü JS import'larına yazar -> Pages. Yeni kök dosya eklersen buradaki `cp` listesine ekle |
| `scripts/pipeline.py`, `auto_fansub.yml` | ESKİ, kullanılmıyor (Doodstream, eski `animes.json`). Kullanıcı istemedikçe dokunma |

`mes.py` mes-anime kökünden çalıştırılır ve video deposunu `../<depo>` olarak bekler
(yoksa `depo.hazirla()` klonlar). Yeni iş eklerken mantığı `araclar/` içine koy, `mes.py`'ye
sadece komut ekle.

## Sık görevler

- **Tek komut yeni anime:** `python3 mes.py yeni <depo> "Ad" --kaynak <klasör>` (kapak/kategori AniList'ten, 480p workflow dahil) veya adım adım `python3 mes.py sihirbaz`
- **Yeni bölüm(ler):** `python3 mes.py ekle <depo> <video|klasör> [--sezon N] [--bolum M] [--devam]`
- **Bölüm klasörleri depoda, liste eksik:** `python3 mes.py guncelle <depo>`
- **Video deposunu klonlarken** `.ts` dosyalarını indirme (depo 8 GB+): `python3 mes.py klonla <depo>`
  veya `git clone --depth 1 --filter=blob:none --no-checkout` + `git sparse-checkout set --no-cone '/*' '!*.ts'`.
  Hafif klonda `git ls-tree -l`, `git log -p` gibi blob içeriğine bakan komutlar videoları indirmeye başlar.

## Test

Otomatik test yok. Değişiklik sonrası:

- `python3 -m py_compile mes.py araclar/*.py`
- `python3 mes.py guncelle opm --gonderme` -> yeni bölüm yazmamalı ve `git -C ../opm diff` boş olmalı.
- `ekle` testi: `git init` ile sahte bir `../deneme` deposu, `katalog.guncelle(..., ad=...)`, ffmpeg
  `lavfi testsrc` + `sine` + gömülü `.srt` ile test videosu, `VIDEO_SECRET_KEY=... python3 mes.py ekle deneme video.mkv --gonderme`.
- İndirme testi: test videosunu `VIDEO_SECRET_KEY=__VIDEO_SECRET_KEY__` ile kodla (yerel sayfa bu
  yer tutucuyu anahtar olarak kullanır), Playwright ile düğmeye bas, çıkan MP4'ü
  `ffmpeg -v error -i x.mp4 -f null -` ile doğrula. Chromium'u `LANG=C.UTF-8` ile çalıştır,
  yoksa Türkçe karakterli dosya adları "download" olur.
- Site testinde hem 480p'si OLAN hem OLMAYAN bölümü aç ve `pageerror` dinle; `window.mesAnime.player.ready`
  ve `hls.levels` kontrol et. Yerel sitede (localhost, kilit yer tutucusu) anahtar `__VIDEO_SECRET_KEY__`; test videoları bu anahtarla kodlanmalı
  (yoksa fragParsingError alırsın). Playwright'ta `favicon.ico` fetch'i başarısız görünür, gerçek tarayıcıda sorun yok.
- Site: `python3 -m http.server` ile aç, tarayıcıda ana sayfa kartı, bölüm sayısı, sezon
  sekmeleri ve altyazı listesini kontrol et. Videolar yerelde yoksa `.ts` 404'leri normaldir.
  `raw.githubusercontent.com` isteklerini yerel `../opm` dosyalarına yönlendirerek (ör.
  Playwright `page.route`) çevrimdışı test edilebilir.

## Dikkat

- `raw.githubusercontent.com` ~5 dk önbellekler; push sonrası değişiklik hemen görünmeyebilir.
- Video depoları herkese açık olmalı (raw URL'leri kimlik doğrulamasız okunur).
- Commit mesajları Türkçe, `feat:` / `fix:` / `style:` / `chore:` önekleriyle.
- Video deposuna ve `master`'a push etmeden önce kullanıcıdan onay al.
