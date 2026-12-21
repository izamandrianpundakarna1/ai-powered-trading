# Glossary

Istilah proyek yang dipakai di kode, UI, dan percakapan. Satu istilah, satu arti.

- **Terminal** — Aplikasi lokal ini: satu layar untuk melihat pasar, membaca sinyal, dan bertanya. Bukan robot trading; tidak pernah mengirim order.
- **Pairs** — Daftar instrumen yang bisa dipilih di terminal: 27 pasangan forex (AUD/CAD sampai USD/JPY) plus BTC/USDT; GOLD/XAUUSD tidak termasuk. Di proyek ini "pairs" berarti daftar simbol, bukan strategi pairs-trading (spread/korelasi dua instrumen).
- **Simbol** — Satu instrumen yang sedang dilihat, ditulis BASE/QUOTE (contoh: BTC/USDT).
- **Timeframe** — Interval satu candle: 15m, 1H, 4H, atau 1D.
- **Snapshot** — Keadaan satu simbol pada satu timeframe saat diminta: candle, indikator, order flow, sinyal, berita. Data yang sama dipakai UI dan mesin tanya-jawab.
- **Sinyal** — Olahan deterministik snapshot menjadi bias, skor, keyakinan, dan level. Bukan nasihat keuangan dan bukan jaminan.
- **Bias** — Arah yang tertulis di sinyal: LONG (skor >= +20), SHORT (skor <= -20), atau NEUTRAL.
- **Skor** — Angka -100..+100 hasil penjumlahan empat faktor (tren, momentum, mean reversion, order flow); setiap poin bisa dilacak ke alasan.
- **Keyakinan** — Seberapa kuat snapshot mendukung bias yang tertulis, 0-100%.
- **Alasan** — Rincian per faktor (dampak dan teks penjelasan) yang ditampilkan di panel sinyal.
- **Catatan risiko** — Peringatan yang menempel pada sinyal, mis. volatilitas di atas normal atau order flow tidak tersedia.
- **Order flow** — Bacaan aktivitas transaksi terkini Bitcoin dari bursa (order book dan taker flow). Untuk forex: tidak tersedia.
- **Market cap (CMC)** — Enrichment CoinMarketCap untuk BTC: kapitalisasi pasar, volume 24 jam, dominasi, peringkat, suplai. Bukan input sinyal; hanya tampilan dan bahan jawaban.
- **Mesin aturan** — Penjawab fitur "Tanya terminal" tanpa model bahasa: kata kunci diarahkan ke isi snapshot.
- **Mesin LLM** — Penjawab opsional yang menulis jawaban dari snapshot lewat model bahasa. Bila gagal, selalu jatuh ke mesin aturan.
- **Tema** — Pasangan warna permukaan dan teks terminal: gelap atau terang.
- **Watchlist** — Kolom daftar pairs di kiri layar: tiap pair menampilkan harga dan perubahan 24 jam. Di layar sempit berubah menjadi strip horizontal.
- **Sumber** — Penyedia datanya: Binance public mirror (crypto), Yahoo Finance (forex), Frankfurter/ECB (cadangan harian), Google News dan Cointelegraph (berita).
