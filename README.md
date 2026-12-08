# MesAnime

GitHub Pages üzerinde çalışan, şifreli ve parçalı (AES-128 HLS) anime izleme sitesi.

- **Bu depo (`mes-anime`)**: site (`index.html`), anime depolarının listesi (`data/depolar.txt`)
  ve yönetim aracı (`mes.py`).
- **Video depoları (ör. `mesflit/opm`)**: bölümlerin şifreli video parçaları, altyazıları ve
  o animenin bilgilerini tutan `mes.anime` dosyası.

Site açılırken `data/depolar.txt`'deki her deponun `mes.anime` dosyasını doğrudan GitHub'dan okur.
Yeni bölüm için mes-anime'ye dokunmak gerekmez, sadece video deposuna push edilir.

## Hızlı başlangıç

    python3 mes.py sihirbaz                                     # adım adım sorarak ekler
    # veya tek komutla (kapak + kategori AniList'ten otomatik bulunur, 480p workflow kurulur):
    python3 mes.py yeni deathnote "Death Note" --kaynak ~/İndirilenler/deathnote/

İstersen iki adımda da yapabilirsin:

    python3 mes.py yeni deathnote "Death Note"
    python3 mes.py ekle deathnote ~/İndirilenler/deathnote/

İlk komut GitHub'da depoyu açar, kapağı ve kategoriyi otomatik bulur, 480p iş akışını kurar,
`mes.anime`'yi oluşturur ve siteye ekler. İkincisi (NVIDIA GPU varsa `h264_nvenc` + paralel
kodlamayla) videoları şifreler, altyazıları hazırlar ve her bölümü ayrı ayrı gönderir.
Yarıda kesilirse aynı komutu `--devam` ile tekrar çalıştırman yeterli.

## Özellikler

- Türkçe altyazı (varsayılan), İngilizce yedek; seçilen dil (veya kapalı) hatırlanır
- Kaldığın yerden devam et, "İzlemeye Devam Et" satırı, izlenen bölümlerde ✓ işareti
- Sezon sekmeleri, otomatik sonraki bölüm, `Shift+N` / `Shift+P` kısayolları
- Paylaşılabilir bölüm linkleri (`#/izle/opm/s1-ep3`), sayfa yenilenince bölüm kaybolmaz
- **İndirme**: bölümü MP4, altyazıları SRT olarak indirme (bkz. "İndirme nasıl çalışır?")
- **Kalite seçimi**: bölümün 480p kopyası varsa Otomatik / 1080p / 480p menüsü; internet yavaşsa kendiliğinden düşer (kopyaları video deposundaki `resize.py` üretir)
- Arama (anime adı ve kategoride)
- Uygulama gibi yükleme: telefonda tarayıcı menüsü -> "Ana ekrana ekle" (kendi simgesiyle tam ekran açılır)
- Link paylaşınca önizleme görseli (WhatsApp, Telegram, X, Discord)
- Yükleniyor / hata ekranı ("Tekrar dene"), 404 sayfası, klavye ve ekran okuyucu desteği

## Depo yapısı

    mes-anime/
    ├── index.html             # Sayfa iskeleti (HTML) + kilit satırı ve şifre ekranı
    ├── 404.html               # Bulunamayan sayfa (eski linkleri yeni adrese yönlendirir)
    ├── manifest.webmanifest   # "Ana ekrana ekle" / uygulama olarak yükleme bilgisi
    ├── assets/
    │   ├── css/
    │   │   ├── temel.css      #   renkler, üst bar, düğmeler, alt bilgi, yükleniyor/hata
    │   │   ├── anasayfa.css   #   anime kartları, "İzlemeye Devam Et"
    │   │   └── izleme.css     #   oynatıcı, bölüm listesi, indirme, altyazı görünümü
    │   ├── js/                #   (tarayıcının kendi modülleri; derleme adımı yok)
    │   │   ├── uygulama.js    #   giriş noktası: açılış ve sayfa yönlendirme
    │   │   ├── ayarlar.js     #   sabitler (dil adları, CDN adresleri)
    │   │   ├── durum.js       #   paylaşılan durum (konsolda: window.mesAnime)
    │   │   ├── veri.js        #   depolar.txt + mes.anime okuma
    │   │   ├── anasayfa.js    #   ana sayfa, arama, devam et
    │   │   ├── izleme.js      #   bölüm sayfası, sezon sekmeleri, kısayollar
    │   │   ├── oynatici.js    #   hls.js + Plyr, altyazı, kalite menüsü, kaldığın yer
    │   │   ├── indirme.js     #   MP4/480p/SRT indirme
    │   │   ├── sifre.js       #   video anahtarı (SHA-256), enc.key yakalayıcı
    │   │   ├── kayit.js       #   localStorage (ilerleme, tercihler)
    │   │   ├── gezinme.js     #   #/izle/... adresleri
    │   │   └── yardimci.js    #   küçük yardımcılar
    │   └── icons/             #   simge (svg/png/ico), paylaşım önizlemesi (og.jpg)
    ├── mes.py                 # Yönetim aracı: yeni / ekle / guncelle / klonla / altyazi / anahtar
    ├── araclar/               # mes.py'nin modülleri
    │   ├── ayar.py            #   ortak ayarlar (GitHub kullanıcı adı, yollar, dil adları)
    │   ├── video.py           #   videoyu şifreli HLS'e çevirme
    │   ├── altyazi.py         #   altyazı çıkarma / temizleme / çeviri
    │   ├── katalog.py         #   mes.anime okuma / yazma / güncelleme
    │   └── depo.py            #   git: hafif klon, gönderme, yeni depo, depolar.txt
    ├── data/
    │   ├── depolar.txt        # Sitede görünecek anime depoları (her satıra bir tane)
    │   ├── opm.jpg            # Eski kapak (artık opm/poster.jpg kullanılıyor)
    │   └── processed.txt      # pipeline.py'nin kaydı (kullanılmıyor)
    ├── scripts/pipeline.py    # ESKİ: torrent + Doodstream hattı (kapalı, bkz. aşağı)
    └── .github/workflows/
        ├── deploy.yml         # master'a push -> anahtarı ve sürümü gömer, GitHub Pages'e yayınlar
        └── auto_fansub.yml    # ESKİ: pipeline.py'yi çalıştırır (sadece elle)

Video depoları mes-anime'nin **yanında** durur (`mes.py` onları `../<depo>` olarak arar, yoksa kendisi klonlar):

    ~/
    ├── mes-anime/
    ├── opm/
    └── deathnote/

## Kurulum (telefon veya PC, her cihazda bir kere)

Telefonda (Termux):

    pkg install -y git gh python ffmpeg
    gh auth login                        # "yeni" komutunun depo açabilmesi için
    git clone https://github.com/mesflit/mes-anime.git && cd mes-anime
    pkg install -y python-cryptography   # sitedeki kilidi açmak için (sadece "anahtar" komutu)
    # ~/.mes-anime-sifre dosyasını diğer cihazından güvenli bir yolla kopyala (ilk cihazsa: python3 mes.py kilit-kur)
    python3 mes.py anahtar               # video anahtarını siteden alıp bu cihaza kaydeder

Bunun dışında harici Python paketi gerekmez (otomatik Türkçe çeviri standart kütüphaneyle çalışır).

PC'de: git, Python, ffmpeg ve [gh](https://cli.github.com) kur, sonra son dört satır aynı
(Windows'ta `python3` yerine `python`).

GitHub Pages ayarı (bir kere): Settings -> Pages -> Source -> GitHub Actions

## Şifre anahtarı (VIDEO_SECRET_KEY)

Videolar bu anahtarla şifrelenir. **Tüm cihazlarda aynı anahtar olmalı**, yoksa o cihazla
eklenen bölümler sitede oynamaz.

- Asıl anahtar GitHub'da secret olarak durur (Settings -> Secrets -> Actions -> `VIDEO_SECRET_KEY`).
  GitHub onu bir daha göstermez. Site yayınlanırken sayfaya **günün şifresiyle kilitli** yazılır
  (bkz. "Günlük şifre").
- `python3 mes.py anahtar` anahtarı yayındaki siteden alır (kilidi bu cihazdaki ana anahtarla açar)
  ve `~/.mes-anime-anahtar` dosyasına kaydeder. Cihazda anahtar yoksa `ekle` de bunu kendisi yapar.
- `mes.py` anahtarı sırayla şuradan arar: `VIDEO_SECRET_KEY` ortam değişkeni -> `~/.mes-anime-anahtar` -> site.
- `python3 mes.py anahtar` cihazdaki anahtarın sitedekiyle aynı olup olmadığını da kontrol eder.
  "AYNI DEĞİL" derse `~/.bashrc`'deki eski `export VIDEO_SECRET_KEY=...` satırını sil.
- Not almak istersen: `python3 mes.py anahtar --goster`
- Site başka adresteyse: `MES_SITE=https://adres/ python3 mes.py anahtar`
- **GitHub'daki secret'ı asla değiştirme.** Değişirse eski bölümlerin hepsi oynatılamaz
  (yeniden kodlanmaları gerekir).

İlk kez kuruluyorsa (secret hiç yoksa):

    gh secret set VIDEO_SECRET_KEY -R mesflit/mes-anime -b "$(openssl rand -hex 32)"

sonra `python3 mes.py kilit-kur` (günlük şifre) ve `python3 mes.py anahtar`.

## Günlük şifre

Site açılınca şifre sorar. Şifre **her gün 00:00'da (Türkiye) değişir**, sadece sende durur.

    python3 mes.py sifre                 # bugünün şifresi (ör. ABCD-EFGH-JKMN-PQRS)
    python3 mes.py sifre --yarin         # yarınınki

- Şifre büyük/küçük harf, boşluk ve tireye bakmaz. Doğru girince o tarayıcı gün bitene kadar
  hatırlar; gün dönünce tekrar sorar. "🔒 Kilitle" düğmesi oturumu hemen kapatır.
- Şifre, `~/.mes-anime-sifre` dosyasındaki **ana anahtardan** hesaplanır (GitHub'da
  `SITE_SIFRE_ANAHTARI` secret'ı). Bu dosyayı kimseyle paylaşma, yedeğini şifre yöneticisinde tut.
  Başka cihazda da şifre görmek istersen dosyayı oraya güvenli bir yolla kopyala.
- İlk kurulum (bir kez): `python3 mes.py kilit-kur`. Ana anahtarı üretir, GitHub secret'larını
  yazar (`SITE_SIFRE_ANAHTARI` bu depoya, `VIDEO_SECRET_KEY` her video deposuna; 480p iş akışı
  anahtarı artık siteden okuyamaz) ve siteyi yayınlar.
- Ana anahtar ele geçtiyse: `python3 mes.py kilit-kur --yeni`. Eski şifrelerin hepsi geçersiz olur.

## Video anahtarını yenileme

Video anahtarı (`VIDEO_SECRET_KEY`) ele geçtiyse:

    python3 mes.py anahtar-yenile            # yeni anahtar üretir, GitHub'da işi başlatır
    python3 mes.py anahtar-yenile --bitti    # iş yeşil bitince: yeni anahtarı bu cihaza kaydeder

İş GitHub Actions'ta ("Video Anahtarını Yenile") çalışır, telefonda değil. Her parça eski anahtarla
çözülüp yeni anahtarla aynı IV ile şifrelenir (yeniden kodlama yok, oynatma listeleri aynı kalır) ve
iki kez doğrulanır. Sonra **her video deposunun git geçmişi sıfırlanır** (eski anahtarla şifreli
parçalar geçmişte kalmasın diye; geri alınamaz). Önce bütün depolar geçici `anahtar-yenileme` dalına
hazırlanır; biri bile başarısız olursa hiçbir ana dal değişmez. Hepsi hazırsa ana dallar çevrilir,
secret'lar yenilenir ve site yeniden yayınlanır. İş bitene kadar yeni bölüm ekleme. Bitince diğer
cihazlarda `python3 mes.py anahtar` ve video klasörlerini yeniden klonla. İş için geçici olarak
`gh auth token` secret olarak verilir; iş bitince (başarısız olsa da) silinir.

Nasıl çalışır: site statik olduğu için şifreyi kontrol eden bir sunucu yok. Bu yüzden video anahtarı
sayfaya açık yazılmaz; günün şifresiyle kilitlenip yazılır (PBKDF2-SHA256 600.000 tur + AES-256-GCM,
`araclar/kilit.py`). Şifreyi bilmeyen anahtarı çözemez, dolayısıyla videoları da çözemez. Şifre
~78 bitlik rastgele değer olduğu için deneme yanılmayla bulunamaz. Her gece `deploy.yml` siteyi yeni
günün kilidiyle yeniden yayınlar (bugün + yarın yazılır, gece yayını gecikirse de yeni günün şifresi çalışır).

Bilmen gerekenler:
- Bir kez giriş yapan biri video anahtarını saklayabilir; tarayıcıda oynayan her videoda bu kaçınılmaz.
  Şüphelenirsen `VIDEO_SECRET_KEY` yenilenip bölümler yeniden şifrelenmeli.
- Bu sistemden önce anahtar sayfada açık duruyordu; o zamandan kopyalayan biri hâlâ videoları çözebilir.
- Anime adları, kapaklar ve altyazılar herkese açık video depolarında durduğu için gizli değildir.
- GitHub, 60 gün hiç commit olmayan depoda zamanlanmış işleri kapatabilir. İş akışı bunu önlemek için
  kendini her gece yeniden etkinleştirir. Yine de `mes.py sifre` "Sitede bugünün kilidi yok" derse:
  `gh workflow run deploy.yml -R mesflit/mes-anime`

## İki cihazdan çalışmak

Cihaz değiştirdiğinde önce diğer cihazın gönderdiklerini al:

    cd ~/mes-anime && git pull
    cd ~/opm && git pull               # çalışacağın anime deposunda

Aynı animeye aynı anda iki cihazdan bölüm ekleme.

## mes.py komutları

Hepsi mes-anime klasöründen çalıştırılır. `python3 mes.py <komut> -h` ayrıntıları gösterir.
Gönderme (git push) istemezsen her komuta `--gonderme` ekle.

### sihirbaz — adım adım ekleme

    python3 mes.py sihirbaz      # veya argümansız: python3 mes.py

Komut ezberlemeden Türkçe sorularla yeni anime açar veya var olan animeye bölüm ekler.

### yeni — yeni anime

    python3 mes.py yeni <depo> ["<Anime Adı>"] [--kategori Gerilim] [--kapak resim.jpg] [--kaynak klasör]

1. `--kapak` veya `--kategori` verilmezse AniList'ten otomatik bulur
2. GitHub'da `mesflit/<depo>` yoksa **herkese açık** olarak açar (`gh` gerekir; yoksa elle aç)
3. Videolar olmadan `../<depo>`'ya klonlar, 480p `resize.py` + Actions iş akışını kurar (`--resize-yok` ile kapatılabilir)
4. `mes.anime` + `poster.jpg` oluşturup gönderir; `--kaynak` verildiyse bölümleri de hemen ekler
5. `data/depolar.txt`'ye ekler ve mes-anime'yi gönderir

`<depo>` adı sitedeki kimlik olur (linkler `#/izle/<depo>/...`). **Sonradan değiştirme.**

### ekle — bölüm ekle

    python3 mes.py ekle <depo> <video veya klasör> [seçenekler]

| Seçenek | Açıklama |
|---|---|
| `--sezon 2` | Sezon numarası (varsayılan 1) |
| `--bolum 5` | İlk bölüm numarası (varsayılan: o sezonun son bölümü + 1) |
| `--devam` | Klasörde zaten ekli bölümleri atlar, kaldığı yerden devam eder |
| `--kodlayici oto` | Video kodlayıcı: `oto` (RTX/NVIDIA varsa `nvenc`, yoksa `cpu`), `nvenc`, `cpu` |
| `--paralel 3` | Aynı anda kodlanacak bölüm sayısı (`0`: otomatik — GPU'da 3, CPU'da 1) |
| `--baslik "Ad"` | Bölüm başlığı (tek dosyada; varsayılan "N. Sezon M. Bölüm") |
| `--altyazi tr:dosya.srt` | Hazır altyazı (tek dosyada; tekrar verilebilir). Dil yazılmazsa `tr` |
| `--ceviri-yok` | İngilizceden Türkçeye çevirme |
| `--hiz ultrafast` | ffmpeg hızı (`ultrafast` hızlı ama büyük dosya, `medium` yavaş ama küçük) |

Her video için:

1. **Video**: Japonca ses varsa onu, yoksa ilk sesi seçer; 6 sn'lik AES-128 şifreli HLS yapar (NVIDIA GPU varsa `h264_nvenc` ile çok daha hızlı)
2. **Altyazı**: `--altyazi` verilenler -> videodaki gömülü Türkçe (`tr.vtt`) ve İngilizce (`en.vtt`) -> `tr.vtt` yoksa otomatik çeviri. Hepsi temizlenir (fansub notları, ASS çizimleri, tekrarlar)
3. **mes.anime** güncellenir
4. **Gönderilir** (commit + push) ve yüklenen `.ts` dosyaları diskten silinir (birden fazla bölümde sonraki bölümler push sırasında paralel kodlanır)

Klasör verilirse videolar doğal sırayla işlenir (`bolum2` < `bolum10`); başlamadan önce
hangi dosyanın hangi bölüm olacağı listelenir. Her bölüm ayrı gönderildiği için yarıda
kesilirse yapılanlar kaybolmaz; kalanlar için aynı komutu `--devam` ile tekrar çalıştır.

### guncelle — listeyi yenile

    python3 mes.py guncelle <depo>

Bölüm klasörlerini elle eklediysen / sildiysen `mes.anime`'yi klasörlere göre yeniler ve gönderir.

### klonla — videolar olmadan indir

    python3 mes.py klonla <depo>

Video deposu 8 GB+; bu komut sadece `m3u8`/`vtt`/`mes.anime` indirir (~3 MB).
Zaten tam klon varsa `.ts` dosyalarını diskten kaldırır. (`ekle` ve diğerleri gerekirse kendisi klonlar.)

### altyazi — toplu altyazı işleri

    python3 mes.py altyazi temizle <depo>          # tüm .vtt'leri temizle
    python3 mes.py altyazi cevir <depo> [--hepsi]  # tr.vtt olmayanları çevir (--hepsi: hepsini)

## mes.anime dosyası

Her video deposunun kökünde durur. JSON biçimindedir, yollar depo köküne göredir:

    {
      "title": "One Punch Man",
      "category": "Aksiyon",
      "poster": "poster.jpg",
      "episodes": [
        {"path": "s1/ep1", "title": "1. Sezon 1. Bölüm", "subtitles": ["tr", "en"]},
        {"path": "s3/ep0", "title": "3. Sezon 0. Bölüm", "subtitles": ["tr", "en"]}
      ]
    }

| Alan | Açıklama |
|---|---|
| `title` | Sitede görünen anime adı |
| `category` | Kartta ve aramada görünür (ör. `Aksiyon`) |
| `poster` | Depodaki dosya adı (`poster.jpg`) veya tam URL. Boşsa kartta isim yazar |
| `episodes[].path` | Bölüm klasörü. İçinde `index.m3u8` olmalı |
| `episodes[].title` | Bölüm adı. Elle değiştirilebilir, `mes.py` üzerine yazmaz |
| `episodes[].subtitles` | O klasördeki `<dil>.vtt` dosyaları (`tr` önce) |
| `episodes[].variants` | Düşük kalite kopyaları: `[{"name": "480p", "path": "480p", "bandwidth": ..., "resolution": "854x480"}]`. Video deposundaki `resize.py` yazar |
| `episodes[].bandwidth`, `resolution` | Orijinalin bit hızı ve çözünürlüğü (`resize.py` yazar) |
| `episodes[].no_variants` | Orijinal zaten küçük, kopya gerekmez (`resize.py` yazar) |
| `id` (isteğe bağlı) | Animenin site kimliği. Yoksa depo adı (`opm`) kullanılır |
| `episodes[].id` (isteğe bağlı) | Yoksa `path`'ten üretilir: `s1/ep1` -> `s1-ep1` |

İnce noktalar:

- **Kimlikleri değiştirme.** Anime kimliği (depo adı) ve bölüm kimliği (`s1-ep1`) izleme
  geçmişinin, "kaldığın yer"in ve paylaşılan linklerin anahtarıdır. Depo adını veya klasör
  adını değiştirirsen izleyicilerin ilerlemesi sıfırlanır.
- **Sezon numarası** bölüm kimliğinin başındaki `sN`'den okunur. Klasörler `sN/epM` düzeninde olmalı.
- **Bölüm sırası** dosyadaki sıradır. `mes.py` sezon ve bölüm numarasına göre sıralar
  (`ep0` sezonun ilk bölümü olur).
- Geçersiz JSON (ör. fazladan virgül) o animenin sitede hiç görünmemesine yol açar.
  Elle düzenledikten sonra `python3 -m json.tool ../opm/mes.anime` ile kontrol et.

## data/depolar.txt

    # Yorum satırı
    mesflit/opm
    mesflit/baska-anime@dev      # main dışındaki bir dal

    # Uzun animelerde birden fazla depoyu tek anime altında birleştirme:
    mesflit/bleach-s1 + mesflit/bleach-s2
    bleach = mesflit/bleach-p1 + mesflit/bleach-p2   # ortak site kimliğiyle

- Sıra = ana sayfadaki sıra. `mes.py yeni` satırı kendisi ekler.
- **Çoklu depo birleştirme:** 100+ bölümlük serilerde depoları sezonlara/parçalara bölebilirsin (`bleach-s1`, `bleach-s2`). Ya `depolar.txt`'de `+` ile aynı satıra yaz, ya da `mes.py yeni bleach-s2 "Bleach" --kimlik bleach --sezon 2` ile her iki deponun `mes.anime` dosyasına aynı `"id"`yi ver — site bölümleri tek anime kartı ve tek sezon sekmeleri altında otomatik birleştirir (bölüm yollarının çakışmaması için 2. depoyu `--sezon 2` veya `--bolum 51` ile başlat).
- Bir deponun `mes.anime`'si okunamazsa (yok, bozuk JSON) o anime atlanır, diğerleri görünür.
  Sebep tarayıcı konsolunda yazar.

## İndirme nasıl çalışır?

İzleme sayfasında Önceki/Sonraki'nin yanında tek bir **"⬇ İndir"** düğmesi var. Tıklayınca menü açılır:
bölüm (MP4), varsa 480p küçük dosya ve her altyazı (SRT). İndirme sürerken düğmede yüzde görünür,
menüden iptal edilebilir. Menü dışarı tıklayınca veya Esc ile kapanır.

- Bölüm, tarayıcıda parça parça indirilir (6 parça aynı anda), şifresi çözülür ve
  [mux.js](https://github.com/videojs/mux.js) ile tek bir **MP4** dosyasına çevrilir.
  mux.js yüklenemezse veya çeviremezse dosya **.ts** olarak verilir (VLC / MX Player açar).
- İlerleme yüzdesi gösterilir, "✕ İptal" ile durdurulabilir. Aynı anda tek bölüm iner;
  başka bölüme geçince indirme arka planda sürer.
- Altyazılar **.srt** olarak iner (videoyla aynı adla kaydedip oynatıcıda seç).
- Dosya bellekte birleştirildiği için çok eski telefonlarda uzun bölümler zorlanabilir.
- Not: İndirme, şifrelemenin amacını (videonun siteden dışarı çıkmaması) bilerek devre dışı bırakır.

## Yayın (deploy) ve şifreleme nasıl çalışır?

- `master`'a her push'ta ve her gece 00:05'te `deploy.yml` çalışır: `index.html` içindeki
  `__SITE_KILIDI__` yerine günün şifresiyle kilitlenmiş anahtar yazılır ve site GitHub Pages'e yüklenir.
  Secret'lardan biri eksikse yayın durur (korumasız site yayınlanmaz); gizli bir değer yayın
  dosyalarında görülürse de durur.
- Videolar AES-128 ile şifrelidir. Anahtar = `SHA-256(VIDEO_SECRET_KEY)`'in ilk 16 baytı.
  `index.m3u8` anahtarı `enc.key` diye ister; site bu isteği ağa çıkarmadan tarayıcıda üretir.
  Yani video depoları tek başına indirilse bile parçalar oynatılamaz.
- Anahtar sayfada günün şifresiyle kilitlidir (bkz. "Günlük şifre").
- Altyazılar şifresizdir. `raw.githubusercontent.com` VTT'yi `text/plain` sunduğu için
  site onları indirip `text/vtt` olarak oynatıcıya verir.
- İzleme ilerlemesi ve ayarlar sadece tarayıcıda (`localStorage`, `ma:` önekli) tutulur.
- Push sonrası değişikliklerin görünmesi GitHub raw önbelleği yüzünden ~5 dk sürebilir.

## Sorun giderme

| Durum | Çözüm |
|---|---|
| Site doğru şifreyi kabul etmiyor | `python3 mes.py sifre` uyarı veriyor mu bak; gece yayını çalışmadıysa `gh workflow run deploy.yml -R mesflit/mes-anime` |
| `Site okunamadı` | İnternet var mı? Site adresi farklıysa `MES_SITE=https://adres/` |
| Yeni bölüm sitede oynamıyor ama eskiler oynuyor | Anahtar farklı: `python3 mes.py anahtar` ile kontrol et, bölümü tekrar ekle |
| `rejected` (push reddedildi) | Diğer cihaz önce göndermiş: o depoda `git pull`, sonra tekrar |
| `Türkçe altyazı yapılamadı` | İnternet/hız sınırı geçici olabilir; sonra `python3 mes.py altyazi cevir <depo>` |
| `Altyazı resim formatında` | Videonun yanına `.sup` kaydedildi. `.srt` bul, `--altyazi tr:dosya.srt` ile tekrar ekle |
| `gh yok` | `pkg install gh && gh auth login` ya da depoyu github.com/new'den elle aç (herkese açık) |
| Anime sitede yok | `data/depolar.txt`'de var mı? Deponun `mes.anime`'si geçerli JSON mu? |
| Bölüm yanlış numarayla eklendi | Klasörü sil (`git rm -r s1/ep5`), `python3 mes.py guncelle <depo>`, doğru `--bolum` ile tekrar ekle |

## Siteyi geliştirmek

- Derleme adımı yok: dosyayı değiştir, master'a gönder, yayınlanır.
- Yerelde denemek için mes-anime klasöründe `python3 -m http.server` ve tarayıcıda `http://localhost:8000`
  (dosyayı doğrudan açmak çalışmaz, modüller sunucu ister).
- `index.html`'deki `<script id="kilit" type="application/json">__SITE_KILIDI__</script>` satırını
  değiştirme: yayınlarken kilit buraya yazılır; `sifre.js`, `mes.py anahtar` ve Android uygulaması buradan okur.
  Yerelde (`localhost`) yer tutucu doldurulmadığı için site şifre sormadan `__VIDEO_SECRET_KEY__` anahtarıyla açılır.
- Yayında CSS/JS'ye sürüm eklenir (`?v=...`), telefonlar eski dosyayı önbellekten getirmez.
- Simgeyi değiştirmek: `assets/icons/icon.svg` (ve `maskable.svg`), PNG'leri yeniden üret.

## Eski / kullanılmayan

- `scripts/pipeline.py` + `auto_fansub.yml`: SubsPlease RSS'ten torrent indirip altyazıyı
  videoya gömen ve Doodstream'e yükleyen eski hat. Zamanlanmış çalışması kapalı; ürettiği
  `embed_url` bölümleri şu anki oynatıcıyla uyumlu değil ve hâlâ eski `data/animes.json`'a yazar.
  Kullanılmadıkça dokunmayın.
