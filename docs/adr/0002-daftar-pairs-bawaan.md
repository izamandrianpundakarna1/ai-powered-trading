# 0002 — Daftar pairs bawaan: 15 instrumen, tiga grup, tanpa XAU/USD

## Status

Digantikan oleh [0003](0003-daftar-pairs-dari-screenshot-quote.md)

*Dokumen ini dipertahankan sebagai catatan keputusan sementara sebelum daftar pair yang asli
terbaca.*

## Konteks

Pengguna meminta daftar pairs di terminal ditambah "seperti di gambar", dengan catatan XAU/USD
diabaikan. Screenshot yang dikirim tidak memuat daftar pair, dan pertanyaan lanjutan soal path
file tidak terjawab. Terminal tetap harus punya daftar pairs yang bisa dipakai sekarang tanpa
menunggu gambar itu.

## Keputusan

Daftar bawaan berisi 15 instrumen dalam tiga grup, semuanya dari sumber data yang sudah terbukti
jalan di jaringan ini:

- Crypto (Binance): BTC/USDT, ETH/USDT, SOL/USDT, BNB/USDT.
- Forex majors (Yahoo): EUR/USD, GBP/USD, USD/JPY, USD/CHF, USD/CAD, AUD/USD, NZD/USD.
- Forex crosses (Yahoo): EUR/GBP, EUR/JPY, GBP/JPY, AUD/JPY.

XAU/USD dan logam lain tidak masuk. Menambah atau membuang pair cukup lewat registry di
`terminal/config.py`; grup ditentukan oleh field `group` di registry yang sama.

## Konsekuensi

- Daftar ini adalah default, bukan klaim tentang isi gambar yang tidak terbaca. Bila pengguna
  kemudian mengirim daftar aslinya, yang berubah hanya registry.
- Semua pair forex wajib punya kurs di Frankfurter (fallback harian) dan simbol Yahoo yang valid;
  tes registry memeriksa keduanya.
- Watchlist memuat 15 quote sekaligus (cache 60 detik, 8 thread); menambah pair banyak sekaligus
  akan memperlambat refresh pertama.
