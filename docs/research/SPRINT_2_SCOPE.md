# CargoFlow Sprint 2 · Deskew OCR

**Target.** Deskew sebelum OCR harus memperbaiki transkripsi ETA pada scan miring. Referensi Sprint 1: 392/400 field persis, 32/40 bill seluruhnya benar, 34/40 ETA persis, dan 40/40 masuk review. Enam kesalahan ETA muncul pada JPEG miring. Sprint 2 bertumpu pada head PR #1 selama PR tersebut masih draft. [PR #1](https://github.com/arvardy184/cargoflow/pull/1) · [Laporan Sprint 1](EVALUATION_REPORT.md)

| Prioritas | Pekerjaan                                                                                                                                                                               |
| --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P0        | Jalankan ulang baseline Sprint 1 sebelum menyentuh parser. Pertahankan manifest dan hasil historis. Bekukan manifest baru dengan SHA-256 per file.                                      |
| P1        | Bandingkan OCR asli dan deskew hanya pada development. Batasi deskew ke jalur raster pada parser deterministik. Simpan parameter, lalu bekukan kandidat sebelum mengukur holdout.       |
| P2        | Jalankan perbandingan berpasangan pada holdout baru dan lama. Simpan konfigurasi, prediksi, bukti ETA, latensi dan hasil gate. Uji OCR, integrasi MySQL terisolasi dan alur Playwright. |

**Split.** Data sintetis baru berisi dua keluarga layout development dan dua keluarga layout holdout. Pada setiap keluarga, silangkan PNG, JPEG dan PDF scan dengan sudut −4°, 0°, +5° dan ETA ada atau absen. Tambahkan PDF dengan teks tertanam untuk kedua keadaan ETA. Masing-masing split berisi 40 bill. Holdout lama hanya dipakai untuk pembanding historis dan pemeriksaan regresi setelah kandidat dibekukan.

**Pengukuran.** Pakai file yang sama dan verifikasi hash untuk kedua metode, dengan versi dependency, Tesseract, konfigurasi OCR dan mesin yang sama. Laporkan exact match untuk setiap field dan seluruh field, akurasi ETA termasuk ETA tercetak, bill benar pada semua field, prediksi pada field kosong, kegagalan, serta latensi mean dan p95. Tampilkan perubahan berpasangan dan rincian menurut format, sudut dan keberadaan ETA. Setiap file gagal tetap masuk penyebut akurasi.

**Penerimaan.** Pada holdout baru, pulihkan minimal dua ETA secara neto, dengan minimal satu perbaikan neto pada scan miring yang memang mencetak ETA. Pada masing-masing holdout, jumlah bill yang seluruh field-nya benar dan jumlah kecocokan setiap field tidak boleh turun. Prediksi pada PDF teks dan raster 0° baru harus identik. Kegagalan dan prediksi pada field kosong tidak boleh naik, seluruh ekstraksi berhasil masuk review, setiap ETA yang diekstrak harus punya nomor halaman dan baris label yang memuat nilai itu, serta p95 tidak boleh melebihi 120% baseline per holdout. Pilih baseline sebagai default bila salah satu syarat gagal.

**Batas dan risiko.** Koreksi rotasi bisa mengaburkan karakter kecil atau terpicu pada scan lurus. Simpan thumbnail asli dan pertahankan batas input, kontrak API/UI, versi review, persetujuan manusia dan pembuatan satu draft secara transaksional. ETA yang tidak tertulis tetap kosong sampai operator menentukannya secara eksplisit. Corpus sintetis yang kecil hanya mendukung kesimpulan untuk variasi yang diuji.

**Opsi terpisah.** Perbandingan provider LLM memerlukan izin penggunaan API dan anggaran sebelum dijalankan. Deliverable Sprint 2 adalah branch fitur dan draft PR dengan hasil aktual, perintah reproduksi dan pembaruan `PROGRESS.md`.
