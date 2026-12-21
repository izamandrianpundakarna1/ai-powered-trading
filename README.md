# AI Trading Terminal — Bitcoin & Forex

Terminal riset pasar lokal: data publik Bitcoin dan forex, indikator yang dihitung di kode,
order flow Binance, lalu sinyal deterministik yang setiap poinnya bisa ditelusuri ke alasannya.
Versi lokal tidak butuh dependensi pihak ketiga — cukup Python 3.10+ (stdlib) dan browser.
`flask` hanya dipakai entrypoint deploy Vercel (`wsgi.py`), bukan oleh `local_server.py`.

Inspirasinya dari obrolan soal "AI powered trading terminal": data mentah + agen AI yang bisa
ditanya, bukan robot trading yang otomatis membeli/menjual.

## Jalankan

```bash
cd ai-trading-terminal
python local_server.py
# buka http://127.0.0.1:8787
```

Windows: `py -3 local_server.py` atau `python local_server.py` dari folder proyek.
Variabel lingkungan opsional: `PORT` (default 8787), `HOST` (default 127.0.0.1).

## Yang ada di dalamnya

- **Pairs (watchlist)**: 28 instrumen, mengikuti daftar Quote di aplikasi broker yang dikirim
  pengguna (lihat `docs/adr/0003`), lengkap dengan harga dan perubahan 24 jam (`/api/quotes`,
  cache 60 detik):
  - Crypto (Binance spot public mirror): BTC/USDT
  - Forex (Yahoo Finance, alfabetis): AUD/CAD, AUD/CHF, AUD/JPY, AUD/NZD, AUD/USD, CAD/CHF, CAD/JPY,
    CHF/JPY, EUR/AUD, EUR/CHF, EUR/GBP, EUR/JPY, EUR/NZD, EUR/USD, GBP/AUD, GBP/CAD, GBP/CHF,
    GBP/JPY, GBP/NZD, GBP/USD, NZD/CAD, NZD/CHF, NZD/JPY, NZD/USD, USD/CAD, USD/CHF, USD/JPY
  GOLD/XAUUSD tidak disertakan. Timeframe: 15m, 1H, 4H, 1D. Di layar lebar watchlist jadi kolom kiri
  yang bisa di-scroll; di layar sempit jadi strip horizontal.
- **Tema**: gelap dan terang, tombol toggle di kanan atas. Kali pertama mengikuti preferensi OS;
  setelah pengguna memilih, pilihan disimpan di localStorage dan mengalahkan preferensi OS.
- **Font**: Satoshi (400/500/700/900) di-bundle lokal di `public/fonts/` sebagai woff2 — tanpa CDN.
  Semua teks UI memakai Satoshi; angka dan kode pair tetap monospace.
- **Chart**: candlestick canvas tanpa library, volume, EMA20/50, Bollinger 20, VWAP rolling 24 bar,
  crosshair + tooltip OHLC, geser (drag / swipe) untuk melihat bar lama sampai 220 bar, scroll / pinch
  untuk zoom 30-220 bar, tombol "Ke candle terbaru". Warna chart dibaca dari token CSS yang sama
  dengan tema. Data di-refresh otomatis tiap 10 detik (cache server: candle 12 dtk, snapshot 8 dtk).
- **Order flow (semua pair crypto)**: imbalance bid/ask dari order book top 100 level, taker buy/sell
  delta dari 1.000 aggregated trade terakhir, hitungan trade besar >= $50k. Forex tidak punya order book publik.
- **Indikator**: RSI14 (Wilder), MACD(12,26,9), Bollinger %B & width, ATR14, ATR%, VWAP, EMA20/50/200,
  swing high/low 20 bar.
- **Sinyal deterministik**: skor -100..+100 dari empat faktor berbobot
  (tren maks +-25, momentum +-20, mean reversion +-14, order flow +-25).
  Ambang LONG/SHORT di +-20. Level entry/stop/TP dihitung dari ATR (stop 1.5 ATR, TP 1.5R dan 2.5R).
  Confidence diturunkan bila volatilitas di atas 1.5x rata-rata.
- **Tanya terminal**: kotak pertanyaan di UI (`/api/ask`) dengan dua mesin:
  - *rules* (selalu aktif): routing kata kunci ke snapshot yang sama.
  - *llm* (opsional): rantai endpoint OpenAI-compatible; model hanya menerima JSON snapshot,
    diminta menjawab tanpa mengarang angka. Provider dicoba berurutan (mis. Gemini lalu Groq),
    provider yang error/kena 429 dilewati, dan bila semuanya gagal jatuh ke mesin aturan.
  - Penjaga untuk pemakaian publik: batas pertanyaan per IP per menit, batas harian panggilan LLM,
    dan cache jawaban LLM (lihat bagian Konfigurasi).
- **CoinMarketCap (enrichment BTC)**: market cap, volume 24 jam, dominasi, peringkat, suplai
  beredar dari endpoint publik `api.coinmarketcap.com/data-api/v3/cryptocurrency/detail?slug=bitcoin`
  (tanpa API key, sama seperti yang dipakai halaman koinnya; cache 5 menit). Tampil di panel
  Struktur harga dan ikut dijawab "Tanya terminal". Kalau endpoint gagal, blok `cmc` bernilai null
  dan terminal tetap jalan. Quote BTC di watchlist jatuh ke CoinMarketCap bila ticker Binance gagal.
- **News**: Google News RSS per topik + Cointelegraph RSS untuk BTC.
- **MCP server** (`python -m terminal.mcp_server`): stdio JSON-RPC untuk Claude/ChatGPT.
  Tool: `market_snapshot`, `analyze`, `latest_news`, `ask_terminal`.

## Konfigurasi LLM (opsional)

Cara tercepat: salin `.env.example` menjadi `.env`, isi provider, lalu jalankan server.
`terminal/dotenv.py` membaca `.env` sendiri (stdlib, tanpa dependensi) — dulu file itu
dibuat tetapi tidak pernah dibaca, sehingga rantai provider selalu kosong. Environment asli
menang atas `.env`, jadi pengaturan Vercel tidak bisa tertimpa file lokal.

Rantai provider — urutan di `LLM_PROVIDERS` menentukan prioritas:

```bash
# contoh isi .env (atau export di shell, sama saja)
LLM_PROVIDERS=aivokey
AIVOKEY_BASE_URL=https://api.aivokey.dev/v1
AIVOKEY_API_KEY=...
AIVOKEY_MODEL=deepseek-v4.1-flash
AIVOKEY_MAX_TOKENS=1500
AIVOKEY_TIMEOUT=60
```

Provider gaya umum (Gemini, Groq) memakai pola yang sama:

```bash
LLM_PROVIDERS="gemini,groq"
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
```

Catatan Google AI Studio (diuji langsung): endpoint OpenAI-compatible-nya ada di
`/v1beta/openai`, key dari AI Studio bisa berawalan `AQ.` maupun `AIza`. Jangan pakai
`gemini-2.5-flash` — untuk akun baru model itu dijawab `404 This model ... is no longer
available to new users`; pakai `gemini-3.5-flash-lite` (jawab ~4 detik) atau
`gemini-3.5-flash` (lebih lambat karena token thinking). Daftar model yang benar-benar
tersedia bisa dilihat lewat `GET /v1beta/openai/models` dengan header Bearer key.
Model Gemini 3.x juga memakai token "thinking", jadi `MAX_TOKENS` kecil membuat jawaban
terpotong di tengah angka.

- Nama provider bebas; prefix env diturunkan dari namanya (`groq` -> `GROQ_BASE_URL`,
  `GROQ_API_KEY`, `GROQ_MODEL`, opsional `GROQ_MAX_TOKENS` dan `GROQ_TIMEOUT`).
- Hanya provider yang ketiga variabelnya lengkap yang masuk rantai; sisanya dilewati.
- Cara lama dengan satu provider tetap jalan: `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`.
- Default `max_tokens` 600 dan timeout 20 detik per provider. Untuk model reasoning
  (`deepseek-v4.1-flash`, misalnya) token penalaran ikut memakan budget dan sering
  menghabiskan seluruh jatah, jadi pakai `MAX_TOKENS` ~1500 dan `TIMEOUT` 45-60 detik.
  Bila `content` tetap kosong, kode otomatis mengulang sekali dengan budget dua kali lipat.
- MCP server stdio juga memuat `.env`, jadi klien (Claude Desktop) tidak perlu mengirim env.

Penjaga `/api/ask` supaya aman dipakai publik:

| Variabel | Default | Arti |
| --- | --- | --- |
| `ASK_RATE_LIMIT` | 20 | pertanyaan per menit per IP (`0` = mati) |
| `ASK_LLM_DAILY_CAP` | 80 | maksimum panggilan LLM per hari UTC; lewat batas ini `/api/ask` menjawab dengan mesin aturan (`0` = tanpa batas) |
| `ASK_CACHE_TTL` | 300 | detik; hanya jawaban LLM yang di-cache, mesin aturan selalu dihitung ulang agar angka tetap segar |

Batas ini disimpan di memori proses, jadi pada Vercel sifatnya per instance — cukup untuk meredam
penyalahgunaan, bukan kuota global yang keras. Tanpa variabel LLM, terminal tetap jalan penuh
dengan mesin aturan.

## MCP untuk Claude Desktop / klien lain

```json
{
  "mcpServers": {
    "ai-trading-terminal": {
      "command": "python",
      "args": ["-m", "terminal.mcp_server"],
      "cwd": "C:/Users/62812/projects/ai-trading-terminal"
    }
  }
}
```

Contoh pemakaian: minta klien memanggil `analyze` untuk `EUR/USD` timeframe `4h`, lalu tanya
`ask_terminal` dengan pertanyaan bebas.

## Batasan yang jujur

- Forex dari Yahoo Finance tidak punya volume dan order book, jadi VWAP forex memakai rata-rata
  tertimbang waktu (ditandai di UI) dan faktor order flow = 0. Ini disebut juga di panel Catatan risiko.
- Kalau data intraday forex gagal diambil, endpoint mengembalikan kurs referensi harian ECB
  (Frankfurter) tanpa sinyal, dengan pesan di banner.
- Data Binance diambil dari `data-api.binance.vision` (mirror publik) karena `api.binance.com`
  bisa diblokir jaringan setempat.
- CoinMarketCap dipakai lewat endpoint data-api milik halamannya (tanpa key, tidak resmi terdokumentasi).
  Bisa berubah sewaktu-waktu; karena itu hanya enrichment tampilan, dan kegagalannya tidak memengaruhi
  candle, sinyal, atau quote utama.
- Sinyal adalah olahan statistik, bukan nasihat keuangan. Tidak ada eksekusi order.

## Tes

```bash
python -m unittest discover -s tests -v
```

59 tes, semuanya tanpa jaringan: indikator, order flow, aturan sinyal (tren naik/turun/flat,
pengaruh volatilitas), parser RSS, routing pertanyaan, resample candle Yahoo, konsistensi registry
28 pair, derivasi kurs ECB untuk semua pair forex, routing `/api/*`, entrypoint Vercel, plus rantai
provider (urutan, skip, fallback, semua gagal), penjaga `/api/ask` (rate limit, batas harian,
cache), dan loader `.env` (komentar/kutip/`export`, tidak menimpa env asli, file hilang tidak error). Dua tes entrypoint otomatis di-skip kalau `flask` belum terpasang
(`pip install -r requirements.txt`).

## Struktur

```
local_server.py            HTTP server lokal + file statis (stdlib saja)
wsgi.py                    aplikasi Flask untuk Vercel; semua /api/* lewat terminal/api.py
requirements.txt           flask (hanya untuk entrypoint Vercel)
terminal/
  config.py                registry simbol (termasuk grup) & timeframe
  dotenv.py                loader .env (stdlib; environment asli menang)
  api.py                   router JSON API, dipakai local_server.py dan wsgi.py
  providers/               binance.py, yahoo.py, frankfurter.py, coinmarketcap.py, news.py
  indicators.py            SMA/EMA/RSI/MACD/Bollinger/ATR/VWAP/swing
  orderflow.py             book imbalance + taker delta
  signals.py               mesin skor deterministik
  analyst.py               tanya-jawab (rules + rantai provider LLM)
  askguard.py              rate limit per IP, batas harian LLM, kunci cache jawaban
  service.py               orkestrasi snapshot, quotes, cache TTL
  mcp_server.py            MCP stdio server
public/                    index.html, style.css, app.js (vanilla, tanpa CDN)
  fonts/                   Satoshi-400/500/700/900.woff2 (Fontshare, ITF Free Font License)
tests/test_core.py
GLOSSARY.md                istilah proyek
docs/adr/                  keputusan yang sulit dibalik
```

## Deploy ke Vercel

Repo ini jalan di Vercel sebagai situs statis + satu Vercel Function Python:

- `public/` disajikan sebagai file statis di root domain (Vercel menyajikan folder `public/`
  otomatis, jadi tidak perlu konfigurasi tambahan).
- `wsgi.py` adalah aplikasi Flask (`app`) dan berisi satu route `/api/<path:rest>` yang meneruskan
  request ke `terminal.api.dispatch` — router yang sama dengan `local_server.py`, jadi tidak ada
  logika API yang diduplikasi. Runtime Python dideteksi Vercel dari `flask` di `requirements.txt`.
- Tanpa env LLM, `/api/ask` otomatis memakai mesin aturan. Untuk mengaktifkan narasi model, isi
  `LLM_PROVIDERS` + variabel per provider (atau trio `LLM_*` lama) di Environment Variables Vercel,
  plus `ASK_RATE_LIMIT`/`ASK_LLM_DAILY_CAP` sesuai kuota provider gratis yang dipakai.
- Penjaga `/api/ask` menyimpan state di memori function, jadi batasnya berlaku per instance yang
  sedang hidup — bukan kuota global. Untuk pemakaian publik yang ramai, tambahkan rate limit di
  edge (mis. Vercel Firewall) atau pindahkan counter ke KV/Redis.
- Cache TTL berjalan per instance function (tidak ada state global yang dibagi).
- `local_server.py` tidak dipakai di Vercel; dia tetap jalur utama untuk pemakaian lokal karena
  hanya butuh stdlib.
