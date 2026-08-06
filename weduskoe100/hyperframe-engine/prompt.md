Konteks Project:
Saya sedang mengembangkan aplikasi web "Hyper Frame AI Studio" yang secara native menggunakan framework open-source "HyperFrames" dari HeyGen (github.com/heygen-com/hyperframes) untuk men-generate video MP4 dari HTML. Aplikasi utamanya berjalan dengan Next.js.

Tujuan Utama:
Untuk menghindari timeout serverless (Vercel) pada aplikasi Next.js, saya perlu membuat "Microservice Render Asynchronous" terpisah menggunakan Node.js dan Docker. Microservice ini akan di-deploy ke Hugging Face Spaces. Tugasnya hanya menerima file HTML dari Next.js, me-rendernya menggunakan library resmi HyperFrames, lalu menyajikan link MP4-nya.

Spesifikasi Teknis & Arsitektur:

1. Framework: Node.js dengan Express.js.
2. Engine Render: WAJIB menggunakan metode asli bawaan Hyperframes, yaitu melalui Node API `@hyperframes/producer` atau mengeksekusi child_process CLI `npx hyperframes render`.
3. Asynchronous Job Queue: Gunakan sistem antrean in-memory (seperti p-queue) agar server tidak hang jika menerima banyak request bersamaan.
4. Dockerized: Wajib menyertakan Dockerfile yang dikonfigurasi untuk Hugging Face Spaces. (Penting: meskipun kita pakai library Hyperframes, library tersebut menggunakan Puppeteer dan FFmpeg di belakang layar. Jadi Dockerfile TETAP harus menginstal ffmpeg dan dependensi OS Linux untuk headless Chrome/Puppeteer seperti libnss3, libgbm-dev, dll).

Alur Kerja Render (Logika Internal):

1. Endpoint menerima POST request berisi string kode HTML utuh.
2. Simpan string HTML tersebut ke dalam file sementara (misal: `temp/<jobId>/index.html`).
3. Masukkan tugas ke Queue dan langsung return respons JSON ke user (jangan tunggu proses render).
4. Saat Queue berjalan, eksekusi `@hyperframes/producer` atau `npx hyperframes render` pada file HTML tersebut untuk menghasilkan output `.mp4`.

Endpoint API yang Dibutuhkan:

1. POST /api/render
   - Payload: { "html": "<div data-width='...'>...</div>" }
   - Return: { "jobId": "uuid-1234", "status": "pending" }
2. GET /api/status/:jobId
   - Return status job saat ini: "pending" | "rendering" | "completed" | "failed".
3. GET /api/download/:jobId
   - Melakukan streaming (res.download / stream) file output .mp4 ke client.

Fitur Krusial (Wajib Ada):

1. Auto-Cleanup: Hapus folder temporary (berisi file .html awal dan .mp4 hasil render) apabila file sudah sukses di-download ATAU umurnya sudah lebih dari 1 jam. Ini untuk menghemat storage Hugging Face.
2. Docker Shared Memory: Tambahkan pengaturan `--shm-size=1gb` atau solusi anti-crash sejenisnya di konfigurasi Puppeteer/Docker agar tidak OOM (Out of Memory) di environment Docker Hugging Face.

Tugas Anda:
Tolong buatkan kode lengkap untuk microservice ini yang mencakup:

1. `Dockerfile` (lengkap dengan OS dependencies untuk Chrome/Puppeteer & FFmpeg).
2. `package.json`
3. `server.js` (Routing Express & implementasi Queue).
4. `renderer.js` (Logika spesifik menyimpan file HTML dan memanggil engine Hyperframes).
