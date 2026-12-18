# 0001 — Preferensi tema: OS dulu, pilihan eksplisit pengguna menang

## Status

Diterima

## Konteks

Terminal punya dua tema (gelap dan terang) dengan toggle di kanan atas. Pengguna bisa saja
belum pernah menyentuh toggle sementara preferensi OS-nya berubah (mis. mode malam otomatis),
atau sudah pernah memilih secara eksplisit lalu OS berganti.

## Keputusan

- Saat belum ada pilihan tersimpan: tema mengikuti preferensi OS.
- Begitu pengguna menekan toggle: pilihan itu tersimpan dan mengalahkan preferensi OS.
- Kembali mengikuti OS hanya terjadi jika pilihan tersimpan dihapus, bukan otomatis saat OS berubah.

## Konsekuensi

- Tema tidak berkedip saat halaman dibuka jika preferensi OS dibaca sebelum render pertama.
- Berlaku hanya untuk tema; pengaturan lain di terminal tidak punya perilaku "ikuti OS".
- Toggle harus bisa dioperasikan keyboard dan punya nama aksesibel yang menyebut tema tujuan.
