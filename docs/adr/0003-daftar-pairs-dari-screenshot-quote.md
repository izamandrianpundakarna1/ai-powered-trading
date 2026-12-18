# 0003 — Daftar pairs mengikuti screenshot aplikasi quote: 27 forex + BTC/USDT, GOLD dikecualikan

## Status

Diterima — menggantikan [0002](0002-daftar-pairs-bawaan.md)

## Konteks

Pengguna mengirim screenshot layar "Quote" aplikasi broker berisi daftar instrumen yang dia pakai:
27 pasangan forex (AUD/CAD sampai USD/JPY, alfabetis, tanpa EUR/CAD), BTCUSD, dan GOLD. Instruksi
awal tetap berlaku: abaikan XAUUSD — GOLD di aplikasi broker adalah XAU/USD, jadi tidak dimasukkan.

## Keputusan

- Forex: 27 pasangan dari screenshot, urutan alfabetis seperti aplikasinya, di grup "Forex".
- Kripto: satu instrumen, BTC/USDT (padanan BTCUSD di screenshot; sumber harga Binance memakai USDT).
- ETH/USDT, SOL/USDT, BNB/USDT yang sempat ada di daftar default sebelumnya dikeluarkan agar daftar
  sama persis dengan screenshot.
- GOLD/XAUUSD tidak masuk.
- Registry membangun pasangan forex lewat satu helper `_fx(base, quote)`: desimal 3 untuk quote JPY,
  5 untuk lainnya, simbol Yahoo `BASEQUOTE=X`, slug `basequote`.
- Daftar FX didefinisikan sebagai data (`_FX_PAIRS`) di `terminal/config.py`, bukan ditulis satu per
  satu, supaya menambah/menghapus pair cukup mengubah satu baris.

## Konsekuensi

- `/api/quotes` melayani 28 quote (1 crypto + 27 forex). Cold fetch ~1,6 detik dengan 10 thread,
  warm dari cache ~6 ms (TTL 60 detik).
- Setiap pair forex otomatis ikut fallback harian Frankfurter karena kurs diturunkan dari satu tabel
  EUR-based; tes memastikan seluruh pair fx registri terderivasi.
- Tampilan watchlist: dua grup (Crypto 1, Forex 27); di layar 1000px daftar forex bisa di-scroll di
  dalam panel watchlist.
- Kalau daftar di aplikasi broker berubah, perubahan hanya di `_FX_PAIRS` dan tes EXPECTED_FX ikut
  disesuaikan.
