'use strict';
require('dotenv').config();

const express = require('express');
const cors = require('cors');
const morgan = require('morgan');
const path = require('path');
const fs = require('fs');
const { v4: uuidv4 } = require('uuid');
const swaggerUi = require('swagger-ui-express');
const { swaggerSpec } = require('./swagger');
const { renderHtmlToVideo, renderCodeToVideo, deleteJobFiles } = require('./renderer');
const multer = require('multer');

const UPLOADS_DIR = path.join(__dirname, '../temp/uploads');
const upload = multer({ dest: UPLOADS_DIR });

const app = express();
app.set('trust proxy', 1); // Wajib di Hugging Face agar req.ip mendeteksi IP asli client (bukan IP internal proxy)
const PORT = process.env.PORT || 7860;
// Adjusted to store renders in the root directory outside 'src'
const RENDERS_DIR = path.join(__dirname, '../renders');
const MAX_FILE_AGE_MS = 24 * 60 * 60 * 1000;     // 24 hours
const CLEANUP_INTERVAL_MS = 24 * 60 * 60 * 1000; // 24 hours

// ─── Directories ──────────────────────────────────────────────────────────────
if (!fs.existsSync(RENDERS_DIR)) fs.mkdirSync(RENDERS_DIR, { recursive: true });
if (!fs.existsSync(UPLOADS_DIR)) fs.mkdirSync(UPLOADS_DIR, { recursive: true });

// ─── In-Memory Job Store ──────────────────────────────────────────────────────
/** @type {Map<string, object>} */
const jobs = new Map();

// ─── Simple Async Queue (concurrency=1 to save RAM) ──────────────────────────
class SimpleQueue {
  constructor(concurrency = 1) {
    this.concurrency = concurrency;
    this.running = 0;
    this.waiting = [];
  }

  add(fn) {
    return new Promise((resolve, reject) => {
      this.waiting.push({ fn, resolve, reject });
      this._run();
    });
  }

  async _run() {
    if (this.running >= this.concurrency || !this.waiting.length) return;
    this.running++;
    const { fn, resolve, reject } = this.waiting.shift();
    try { resolve(await fn()); }
    catch (e) { reject(e); }
    finally { this.running--; this._run(); }
  }

  get stats() {
    return { running: this.running, waiting: this.waiting.length };
  }

  clear() {
    this.waiting.forEach(({ reject }) => reject(new Error('Queue cleared')));
    this.waiting = [];
  }
}

const renderQueue = new SimpleQueue(1);

// ─── Middleware ───────────────────────────────────────────────────────────────
app.use(cors());
app.use(express.json({ limit: '50mb' })); // Bumping limit slightly just in case assets are large
app.use(morgan('dev'));

// Simple in-memory rate limiter to block scanners/bots
const ipHits = new Map();
setInterval(() => ipHits.clear(), 60 * 1000); // Reset every minute
app.use((req, res, next) => {
  const ip = req.ip || req.connection.remoteAddress || 'unknown';
  const hits = (ipHits.get(ip) || 0) + 1;
  ipHits.set(ip, hits);
  if (hits > 60) {
    return res.status(429).json({ error: 'Too many requests, please try again later.', code: 429 });
  }
  next();
});
// Ekspos folder temp agar headless browser bisa memuat aset (seperti gsap.js) lewat localhost
app.use('/temp', express.static(path.join(__dirname, '../temp')));

app.use(['/api', '/health'], (req, res, next) => {
  const t = process.env.API_TOKEN;
  if (!t || (req.headers.authorization !== `Bearer ${t}` && req.query.token !== t)) {
    return res.status(401).json({ error: 'Unauthorized', code: 401 });
  }
  next();
});

// ─── Swagger UI ───────────────────────────────────────────────────────────────
app.use(
  '/api-docs',
  swaggerUi.serve,
  swaggerUi.setup(swaggerSpec, {
    customCss: `
      .swagger-ui .topbar {
        background: linear-gradient(135deg, #0f0f1a 0%, #1a1a2e 50%, #16213e 100%);
        padding: 12px 0;
      }
      .swagger-ui .topbar-wrapper img { display: none; }
      .swagger-ui .topbar-wrapper::before {
        content: '🎬  HyperFrame Render Service';
        color: #34d399;
        font-size: 1.25rem;
        font-weight: 700;
        font-family: 'Inter', sans-serif;
        letter-spacing: 0.5px;
      }
      .swagger-ui .info .title { color: #1e1e2e; }
      .swagger-ui .btn.execute { background: #10b981; border-color: #10b981; }
      .swagger-ui .btn.execute:hover { background: #059669; }
    `,
    customSiteTitle: 'HyperFrame Render API Docs',
    swaggerOptions: {
      tryItOutEnabled: true,
      displayRequestDuration: true,
      persistAuthorization: true,
    },
  })
);

// ─── Helpers ──────────────────────────────────────────────────────────────────
const formatMB = (bytes) => `${(bytes / 1024 / 1024).toFixed(1)} MB`;

function buildJobResponse(job, req) {
  const out = { ...job };
  delete out.outputPath; // Never expose internal path
  delete out.framesDir;

  if (job.status === 'completed') {
    out.downloadUrl = `${req.protocol}://${req.get('host')}/api/download/${job.id}`;
    out.durationMs = job.completedAt ? job.completedAt - job.startedAt : null;
  }

  out.createdAt = new Date(job.createdAt).toISOString();
  if (job.startedAt) out.startedAt = new Date(job.startedAt).toISOString();
  if (job.completedAt) out.completedAt = new Date(job.completedAt).toISOString();

  return out;
}

// ─────────────────────────────────────────────────────────────────────────────
// ROUTES
// ─────────────────────────────────────────────────────────────────────────────

app.get('/', (req, res) => {
  res.send(`
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>HyperFrame Engine</title>
      <style>
        body { 
          margin: 0; font-family: 'Inter', system-ui, sans-serif; 
          background-color: #0f0f1a; color: #fff; display: flex; 
          flex-direction: column; justify-content: center; align-items: center; 
          height: 100vh; text-align: center; 
        }
        h1 { 
          font-size: 3.5rem; margin-bottom: 0.5rem; 
          background: linear-gradient(135deg, #34d399, #10b981); 
          -webkit-background-clip: text; -webkit-text-fill-color: transparent; 
        }
        p { font-size: 1.2rem; color: #a1a1aa; margin-bottom: 2rem; max-width: 600px; line-height: 1.6; }
        a { 
          background-color: #10b981; color: white; text-decoration: none; 
          padding: 14px 28px; border-radius: 8px; font-weight: bold; 
          font-size: 1.1rem; transition: background 0.2s, transform 0.2s; 
          box-shadow: 0 4px 14px 0 rgba(16, 185, 129, 0.39);
        }
        a:hover { background-color: #059669; transform: translateY(-2px); }
        .footer { margin-top: 3rem; font-size: 0.9rem; color: #52525b; }
      </style>
    </head>
    <body>
      <h1>🎬 HyperFrame Engine</h1>
      <p>Microservice asinkronus performa tinggi untuk merender animasi berbasis <b>Hyperframes</b> menjadi video MP4 (H.264).</p>
      <a href="/api-docs">🚀 Buka Dokumentasi API (Swagger)</a>
      <div class="footer">Versi 1.0.0 &bull; Powered by @hyperframes/producer</div>
    </body>
    </html>
  `);
});

/**
 * @openapi
 * /health:
 *   get:
 *     summary: Health check server
 *     description: Status server, penggunaan memori, dan statistik antrian render.
 *     tags: [System]
 *     responses:
 *       200:
 *         description: Server berjalan normal
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/HealthResponse'
 */
app.get('/health', (req, res) => {
  const mem = process.memoryUsage();
  res.json({
    status: 'ok',
    version: '1.0.0',
    uptime: Math.round(process.uptime()),
    memory: {
      rss: formatMB(mem.rss),
      heapUsed: formatMB(mem.heapUsed),
      heapTotal: formatMB(mem.heapTotal),
    },
    queue: renderQueue.stats,
    totalJobs: jobs.size,
    timestamp: new Date().toISOString(),
  });
});

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @openapi
 * /api/render:
 *   post:
 *     summary: Buat job render baru
 *     description: |
 *       Menerima payload HTML dan langsung mengembalikan `jobId`. Render berjalan
 *       **di background** tanpa memblokir response.
 *       Gunakan `GET /api/status/:jobId` untuk memantau progress.
 *     tags: [Render]
 *     requestBody:
 *       required: true
 *       content:
 *         application/json:
 *           schema:
 *             $ref: '#/components/schemas/RenderRequest'
 *     responses:
 *       202:
 *         description: Job berhasil ditambahkan ke antrian
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/RenderResponse'
 *       400:
 *         description: Request tidak valid
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ErrorResponse'
 */
app.post('/api/render', (req, res) => {
  const { html, duration = 5, fps = 30, width = 1280, height = 720 } = req.body;

  // Validation
  if (!html || typeof html !== 'string' || html.trim().length === 0)
    return res.status(400).json({ error: 'html field is required and must be a non-empty string', code: 400 });
  if (duration < 1 || duration > 300)
    return res.status(400).json({ error: 'duration must be between 1 and 300 seconds', code: 400 });
  if (![24, 30, 60].includes(fps))
    return res.status(400).json({ error: 'fps must be 24, 30, or 60', code: 400 });
  if (width < 320 || width > 3840 || height < 240 || height > 2160)
    return res.status(400).json({ error: 'width: 320–3840, height: 240–2160', code: 400 });

  const jobId = uuidv4();
  const outputPath = path.join(RENDERS_DIR, `${jobId}.mp4`);

  jobs.set(jobId, {
    id: jobId,
    status: 'pending',
    progress: 0,
    createdAt: Date.now(),
    startedAt: null,
    completedAt: null,
    downloaded: false,
    outputPath,
    framesDir: null,
    error: null,
    params: { duration, fps, width, height },
  });

  // Enqueue (non-blocking — returns immediately)
  renderQueue
    .add(async () => {
      const job = jobs.get(jobId);
      if (!job) return; // Was deleted before render started
      job.status = 'rendering';
      job.startedAt = Date.now();
      await renderHtmlToVideo({ html, duration, fps, width, height, outputPath, jobId, jobs });
    })
    .then(() => {
      const job = jobs.get(jobId);
      if (job) { job.status = 'completed'; job.completedAt = Date.now(); job.progress = 100; }
    })
    .catch((err) => {
      const job = jobs.get(jobId);
      if (job) { job.status = 'failed'; job.error = err.message; }
      console.error(`[Queue] Job ${jobId} failed:`, err.message);
    });

  res.status(202).json({
    jobId,
    status: 'pending',
    message: 'Render job queued successfully',
    queuePosition: renderQueue.stats.waiting,
  });
});

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @openapi
 * /api/render-html:
 *   post:
 *     summary: Buat job render murni dari file HTML
 *     description: |
 *       Menerima unggahan file `html_file` tunggal.
 *       Parameter lain seperti fps akan otomatis diekstrak dari atribut `data-fps` 
 *       di dalam HTML, atau menggunakan default jika tidak ada.
 *     tags: [Render]
 *     requestBody:
 *       required: true
 *       content:
 *         multipart/form-data:
 *           schema:
 *             type: object
 *             required: [html_file]
 *             properties:
 *               html_file:
 *                 type: string
 *                 format: binary
 *                 description: "File HTML utama yang akan dirender"
 *               fps:
 *                 type: integer
 *                 description: "FPS render (24, 30, atau 60). Jika diberikan, akan menimpa data-fps di HTML."
 *                 enum: [24, 30, 60]
 *     responses:
 *       202:
 *         description: Job berhasil ditambahkan ke antrian
 *       400:
 *         description: Request tidak valid
 */
app.post('/api/render-html', (req, res, next) => {
  if (!fs.existsSync(UPLOADS_DIR)) fs.mkdirSync(UPLOADS_DIR, { recursive: true });
  next();
}, upload.single('html_file'), (req, res) => {
  let html;

  if (req.file) {
    const htmlFilePath = req.file.path;
    try {
      html = fs.readFileSync(htmlFilePath, 'utf8');
      fs.unlinkSync(htmlFilePath); // Hapus file temporary setelah dibaca
    } catch (e) {
      console.error('Failed to read html_file:', e);
      return res.status(500).json({ error: 'Failed to read uploaded html_file', code: 500 });
    }
  }

  // Validation
  if (!html || typeof html !== 'string' || html.trim().length === 0)
    return res.status(400).json({ error: 'html_file upload is required and must not be empty', code: 400 });
  
  // Ekstrak FPS dari req.body.fps atau HTML (default 30) untuk keperluan eksekusi CLI
  let fps = 30;
  if (req.body.fps) {
    fps = parseInt(req.body.fps, 10);
    if (![24, 30, 60].includes(fps)) {
      return res.status(400).json({ error: 'fps must be 24, 30, or 60', code: 400 });
    }
  } else {
    const fpsMatch = html.match(/data-fps=["'](\d+)["']/);
    if (fpsMatch) {
      const parsed = parseInt(fpsMatch[1], 10);
      if ([24, 30, 60].includes(parsed)) fps = parsed;
    }
  }

  const jobId = uuidv4();
  const outputPath = path.join(RENDERS_DIR, `${jobId}.mp4`);

  jobs.set(jobId, {
    id: jobId,
    status: 'pending',
    progress: 0,
    createdAt: Date.now(),
    startedAt: null,
    completedAt: null,
    downloaded: false,
    outputPath,
    framesDir: null,
    error: null,
    params: { duration: 5, fps, width: 1280, height: 720 }, // params visual jika butuh ditampilkan di endpoint
  });

  // Enqueue (non-blocking — returns immediately)
  renderQueue
    .add(async () => {
      const job = jobs.get(jobId);
      if (!job) return; // Was deleted before render started
      job.status = 'rendering';
      job.startedAt = Date.now();
      await renderHtmlToVideo({ 
        html, 
        duration: 5, 
        fps, 
        width: 1280, 
        height: 720, 
        outputPath, 
        jobId, 
        jobs, 
        assets: [] 
      });
    })
    .then(() => {
      const job = jobs.get(jobId);
      if (job) { job.status = 'completed'; job.completedAt = Date.now(); job.progress = 100; }
    })
    .catch((err) => {
      const job = jobs.get(jobId);
      if (job) { job.status = 'failed'; job.error = err.message; }
      console.error(`[Queue] Job ${jobId} failed:`, err.message);
    });

  res.status(202).json({
    jobId,
    status: 'pending',
    message: 'Render job queued successfully (HTML file)',
    queuePosition: renderQueue.stats.waiting,
  });
});

// ─────────────────────────────────────────────────────────────────────────────



/**
 * @openapi
 * /api/status/{jobId}:
 *   get:
 *     summary: Cek status job render
 *     description: |
 *       Poll setiap 2–5 detik untuk memantau progress.
 *       Saat `completed`, response menyertakan `downloadUrl`.
 *     tags: [Status]
 *     parameters:
 *       - in: path
 *         name: jobId
 *         required: true
 *         schema: { type: string, format: uuid }
 *         description: Job ID dari POST /api/render
 *         example: a1b2c3d4-e5f6-7890-abcd-ef1234567890
 *     responses:
 *       200:
 *         description: Status job
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/StatusResponse'
 *       404:
 *         description: Job tidak ditemukan
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ErrorResponse'
 */
app.get('/api/status/:jobId', (req, res) => {
  const job = jobs.get(req.params.jobId);
  if (!job) return res.status(404).json({ error: `Job '${req.params.jobId}' not found`, code: 404 });
  res.json(buildJobResponse(job, req));
});

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @openapi
 * /api/download/{jobId}:
 *   get:
 *     summary: Download hasil render (MP4)
 *     description: |
 *       Stream file `.mp4` ke client. **Hanya tersedia jika status `completed`.**
 *       File **otomatis dihapus** dari server 2 detik setelah download selesai.
 *     tags: [Download]
 *     parameters:
 *       - in: path
 *         name: jobId
 *         required: true
 *         schema: { type: string, format: uuid }
 *         example: a1b2c3d4-e5f6-7890-abcd-ef1234567890
 *     responses:
 *       200:
 *         description: File MP4 di-stream ke client
 *         headers:
 *           Content-Disposition:
 *             schema: { type: string, example: 'attachment; filename="hyperframe-a1b2c3d4.mp4"' }
 *           Content-Type:
 *             schema: { type: string, example: video/mp4 }
 *       400:
 *         description: Render belum selesai
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ErrorResponse'
 *       404:
 *         description: Job atau file tidak ditemukan
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ErrorResponse'
 */
app.get('/api/download/:jobId', (req, res) => {
  const { jobId } = req.params;
  const job = jobs.get(jobId);

  if (!job) return res.status(404).json({ error: `Job '${jobId}' not found`, code: 404 });
  if (job.status !== 'completed') {
    return res.status(400).json({
      error: `Job not ready. Current status: '${job.status}'`,
      progress: job.progress,
      code: 400,
    });
  }

  if (!fs.existsSync(job.outputPath)) {
    return res.status(404).json({ error: 'File not found (may have been auto-cleaned)', code: 404 });
  }

  const stat = fs.statSync(job.outputPath);
  const filename = `render-${jobId.slice(0, 8)}.mp4`;

  res.setHeader('Content-Type', 'video/mp4');
  res.setHeader('Content-Disposition', `attachment; filename="${filename}"`);
  res.setHeader('Content-Length', stat.size);
  res.setHeader('Cache-Control', 'no-cache');

  const stream = fs.createReadStream(job.outputPath);

  stream.on('error', (err) => {
    console.error(`[Download] Stream error for ${jobId}:`, err.message);
    if (!res.headersSent) res.status(500).json({ error: 'Stream failed', code: 500 });
  });

  stream.on('close', () => {
    job.downloaded = true;
    // Auto-delete file 2s after download completes
    setTimeout(() => {
      try {
        if (fs.existsSync(job.outputPath)) {
          fs.unlinkSync(job.outputPath);
          console.log(`[Download] Auto-deleted: ${job.outputPath}`);
        }
      } catch (e) {
        console.warn(`[Download] Delete failed:`, e.message);
      }
    }, 2000);
  });

  stream.pipe(res);
});

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @openapi
 * /api/jobs:
 *   get:
 *     summary: Daftar semua job
 *     description: Semua job di memory server beserta statistik antrian.
 *     tags: [Status]
 *     responses:
 *       200:
 *         description: Daftar job
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/JobListResponse'
 */
app.get('/api/jobs', (req, res) => {
  const allJobs = Array.from(jobs.values())
    .map((job) => buildJobResponse(job, req))
    .sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt));

  const counts = allJobs.reduce(
    (acc, j) => { acc[j.status] = (acc[j.status] || 0) + 1; return acc; },
    { pending: 0, rendering: 0, completed: 0, failed: 0 }
  );

  res.json({ total: allJobs.length, ...counts, queue: renderQueue.stats, jobs: allJobs });
});

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @openapi
 * /api/jobs/{jobId}:
 *   delete:
 *     summary: Hapus job tertentu
 *     description: |
 *       Menghapus job dari memory **dan** semua file terkait (MP4 + temp frames).
 *       > ⚠️ Job dengan status `rendering` tidak bisa dihapus.
 *     tags: [Render]
 *     parameters:
 *       - in: path
 *         name: jobId
 *         required: true
 *         schema: { type: string, format: uuid }
 *         example: a1b2c3d4-e5f6-7890-abcd-ef1234567890
 *     responses:
 *       200:
 *         description: Job berhasil dihapus
 *         content:
 *           application/json:
 *             example:
 *               message: "Job deleted successfully"
 *               filesDeleted: ["/app/renders/a1b2c3d4.mp4"]
 *       400:
 *         description: Job sedang rendering (tidak bisa dihapus)
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ErrorResponse'
 *       404:
 *         description: Job tidak ditemukan
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ErrorResponse'
 */
app.delete('/api/jobs/:jobId', (req, res) => {
  const { jobId } = req.params;
  const job = jobs.get(jobId);

  if (!job) return res.status(404).json({ error: `Job '${jobId}' not found`, code: 404 });
  if (job.status === 'rendering') {
    return res.status(400).json({
      error: 'Cannot delete a job that is currently rendering. Wait for it to complete or fail.',
      code: 400,
    });
  }

  const { deleted, errors } = deleteJobFiles(jobId, RENDERS_DIR);
  jobs.delete(jobId);

  res.json({
    message: `Job ${jobId} deleted successfully`,
    filesDeleted: deleted,
    ...(errors.length && { errors }),
  });
});

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @openapi
 * /api/cleanup:
 *   post:
 *     summary: Trigger cleanup file manual
 *     description: |
 *       Menjalankan proses pembersihan file secara manual.
 *       **Kriteria file yang dihapus:**
 *       - Job sudah diunduh (`downloaded: true`)
 *       - Job berusia > 1 hari
 *       - File orphan di disk (tidak ada di memory) berusia > 30 menit
 *     tags: [System]
 *     responses:
 *       200:
 *         description: Cleanup berhasil
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/CleanupResponse'
 */
app.post('/api/cleanup', (req, res) => {
  const result = runCleanup(true);
  res.json({ message: 'Cleanup completed (force: all data)', ...result });
});

// ─────────────────────────────────────────────────────────────────────────────
// AUTO-CLEANUP ENGINE
// ─────────────────────────────────────────────────────────────────────────────
function runCleanup(force = false) {
  console.log(`[Cleanup] Running... (force: ${force})`);
  const now = Date.now();
  const filesDeleted = [];
  const orphanFilesDeleted = [];
  let freedBytes = 0;
  let jobsCleaned = 0;

  // ── 1. Clean jobs from memory ─────────────────────────────────────────────
  for (const [jobId, job] of jobs.entries()) {
    const isOld = now - job.createdAt > MAX_FILE_AGE_MS;
    const shouldClean = force || job.downloaded || (isOld && (job.status === 'completed' || job.status === 'failed'));

    if (shouldClean) {
      const { deleted } = deleteJobFiles(jobId, RENDERS_DIR);
      filesDeleted.push(...deleted);
      jobs.delete(jobId);
      jobsCleaned++;
      console.log(`[Cleanup] Removed job ${jobId} (downloaded=${job.downloaded}, old=${isOld}, force=${force})`);
    }
  }

  // ── 2. Clean orphan MP4 files (on disk but not tracked in memory) ─────────
  try {
    for (const file of fs.readdirSync(RENDERS_DIR)) {
      if (!file.endsWith('.mp4')) continue;
      const jobId = file.replace('.mp4', '');
      if (!jobs.has(jobId)) {
        const filePath = path.join(RENDERS_DIR, file);
        const stat = fs.statSync(filePath);
        if (force || now - stat.mtimeMs > 30 * 60 * 1000) { // force or older than 30 min
          freedBytes += stat.size;
          fs.unlinkSync(filePath);
          orphanFilesDeleted.push(filePath);
          console.log(`[Cleanup] Orphan deleted: ${filePath}`);
        }
      }
    }
  } catch (e) {
    console.warn('[Cleanup] Error scanning renders dir:', e.message);
  }

  // ── 3. Force Clean Temp Data & Queue ──────────────────────────────────────
  if (force) {
    try {
      const tempDir = path.join(__dirname, '../temp');
      if (fs.existsSync(tempDir)) {
        for (const file of fs.readdirSync(tempDir)) {
          const fullPath = path.join(tempDir, file);
          fs.rmSync(fullPath, { recursive: true, force: true });
          orphanFilesDeleted.push(fullPath);
          console.log(`[Cleanup] Temp data deleted: ${fullPath}`);
        }
      }
    } catch (e) {
      console.warn('[Cleanup] Error scanning temp dir:', e.message);
    }
    
    // Clear waiting queue
    renderQueue.clear();
    // Ensure jobs map is completely empty
    jobs.clear();
  }

  console.log(`[Cleanup] Done — Jobs: ${jobsCleaned}, Orphans: ${orphanFilesDeleted.length}, Freed: ${formatMB(freedBytes)}`);
  return { jobsCleaned, filesDeleted, orphanFilesDeleted, freedBytes };
}

// Schedule auto-cleanup
setInterval(runCleanup, CLEANUP_INTERVAL_MS);
console.log(`[Cleanup] Auto-cleanup scheduled every ${CLEANUP_INTERVAL_MS / 60000} minutes`);

// ─── 404 & Error Handlers ─────────────────────────────────────────────────────
app.use((req, res) => {
  res.status(404).json({ error: `Route '${req.method} ${req.path}' not found`, code: 404 });
});

app.use((err, req, res, _next) => {
  console.error('[Server Error]', err);
  res.status(500).json({ error: 'Internal server error', code: 500 });
});

// ─── Start ────────────────────────────────────────────────────────────────────
app.listen(PORT, '0.0.0.0', () => {
  console.log('');
  console.log('  🎬  HyperFrame Render Service (Hyperframes Powered)');
  console.log('  ─────────────────────────────────────────────');
  console.log(`  🚀  Server   →  http://localhost:${PORT}`);
  console.log(`  📖  Swagger  →  http://localhost:${PORT}/api-docs`);
  console.log(`  ❤️   Health   →  http://localhost:${PORT}/health`);
  console.log('  ─────────────────────────────────────────────');
  console.log(`  Queue concurrency  : 1 (memory-safe)`);
  console.log(`  Auto-cleanup every : ${CLEANUP_INTERVAL_MS / 60000} min`);
  console.log(`  Max file age       : ${MAX_FILE_AGE_MS / 60000} min`);
  console.log('');
});
