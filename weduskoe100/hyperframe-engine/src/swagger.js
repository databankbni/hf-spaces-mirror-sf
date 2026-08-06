const swaggerJsdoc = require('swagger-jsdoc');
const path = require('path');

const options = {
  definition: {
    openapi: '3.0.0',
    info: {
      title: '🎬 HyperFrame Render Service API',
      version: '1.0.0',
      description:
        'Microservice asinkronus untuk merender HTML/CSS/SVG animasi menjadi video **MP4 (H.264)**.\n\n' +
        '### Alur Kerja\n' +
        '1. **POST** `/api/render` → Kirim payload HTML, dapatkan `jobId`\n' +
        '2. **GET** `/api/status/:jobId` → Poll status hingga `completed`\n' +
        '3. **GET** `/api/download/:jobId` → Unduh file `.mp4`\n\n' +
        '> File output otomatis dihapus setelah diunduh atau setelah **1 hari**.',
      contact: {
        name: 'Hyper Frame AI Studio',
      },
    },
    servers: [
      { url: '/', description: '🌟 Current Server (Otomatis mengikuti URL Hugging Face)' },
      { url: 'http://localhost:7860', description: '💻 Local Development (Fallback)' },
    ],
    tags: [
      { name: 'Render', description: 'Membuat & menghapus job render HTML → MP4' },
      { name: 'Status', description: 'Monitoring status & progress job' },
      { name: 'Download', description: 'Unduh hasil render' },
      { name: 'System', description: 'Health check, cleanup & info sistem' },
    ],
    security: [{ bearerAuth: [] }],
    components: {
      securitySchemes: {
        bearerAuth: { type: 'http', scheme: 'bearer' },
      },
      schemas: {
        RenderRequest: {
          type: 'object',
          required: ['html'],
          properties: {
            html: {
              type: 'string',
              description: 'Konten HTML composition lengkap bergaya **Hyperframes** (termasuk tag `<style>` dan `<script>` jika ada).',
              example:
                '<!DOCTYPE html>\n<html>\n<head>\n  <style>\n    body { margin: 0; display: flex; justify-content: center; align-items: center; height: 100vh; background-color: #0f0f1a; color: white; font-family: sans-serif; }\n    .box { font-size: 4rem; font-weight: bold; animation: pulse 2s infinite; }\n    @keyframes pulse { 0% { transform: scale(1); } 50% { transform: scale(1.1); color: #34d399; } 100% { transform: scale(1); } }\n  </style>\n</head>\n<body data-composition-id="demo-1" data-duration="5">\n  <div class="box">🎬 Hyperframes Engine</div>\n</body>\n</html>',
            },
            duration: {
              type: 'number',
              description: 'Durasi video dalam **detik**.',
              default: 5,
              minimum: 1,
              maximum: 300,
              example: 5,
            },
            fps: {
              type: 'integer',
              description: 'Frame per second.',
              default: 30,
              enum: [24, 30, 60],
              example: 30,
            },
            width: {
              type: 'integer',
              description: 'Lebar video (pixel).',
              default: 1280,
              example: 1920,
            },
            height: {
              type: 'integer',
              description: 'Tinggi video (pixel).',
              default: 720,
              example: 1080,
            },
          },
        },
        RenderResponse: {
          type: 'object',
          properties: {
            jobId: { type: 'string', format: 'uuid', example: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890' },
            status: { type: 'string', enum: ['pending'], example: 'pending' },
            message: { type: 'string', example: 'Render job queued successfully' },
            queuePosition: { type: 'integer', description: 'Posisi dalam antrian.', example: 1 },
          },
        },
        StatusResponse: {
          type: 'object',
          properties: {
            jobId: { type: 'string', format: 'uuid', example: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890' },
            status: {
              type: 'string',
              enum: ['pending', 'rendering', 'completed', 'failed'],
              description:
                '`pending` = antri | `rendering` = sedang proses | `completed` = siap download | `failed` = gagal',
              example: 'rendering',
            },
            progress: {
              type: 'integer',
              description: 'Progress 0–100%. Relevan saat `rendering`.',
              minimum: 0,
              maximum: 100,
              example: 45,
            },
            downloadUrl: {
              type: 'string',
              description: 'URL download (hanya ada saat `completed`).',
              example: '/api/download/a1b2c3d4-e5f6-7890-abcd-ef1234567890',
            },
            createdAt: { type: 'string', format: 'date-time' },
            startedAt: { type: 'string', format: 'date-time', nullable: true },
            completedAt: { type: 'string', format: 'date-time', nullable: true },
            durationMs: { type: 'integer', description: 'Lama render (ms).', example: 85000 },
            error: { type: 'string', nullable: true, description: 'Pesan error jika `failed`.', example: null },
          },
        },
        JobListResponse: {
          type: 'object',
          properties: {
            total: { type: 'integer', example: 3 },
            pending: { type: 'integer', example: 1 },
            rendering: { type: 'integer', example: 1 },
            completed: { type: 'integer', example: 1 },
            failed: { type: 'integer', example: 0 },
            queue: {
              type: 'object',
              properties: {
                running: { type: 'integer', example: 1 },
                waiting: { type: 'integer', example: 2 },
              },
            },
            jobs: { type: 'array', items: { $ref: '#/components/schemas/StatusResponse' } },
          },
        },
        CleanupResponse: {
          type: 'object',
          properties: {
            message: { type: 'string', example: 'Cleanup completed' },
            jobsCleaned: { type: 'integer', example: 3 },
            filesDeleted: { type: 'array', items: { type: 'string' }, example: ['/app/renders/abc.mp4'] },
            orphanFilesDeleted: { type: 'array', items: { type: 'string' }, example: [] },
            freedBytes: { type: 'integer', example: 52428800 },
          },
        },
        HealthResponse: {
          type: 'object',
          properties: {
            status: { type: 'string', example: 'ok' },
            version: { type: 'string', example: '1.0.0' },
            uptime: { type: 'number', description: 'Uptime dalam detik', example: 3600 },
            memory: {
              type: 'object',
              properties: {
                rss: { type: 'string', example: '128 MB' },
                heapUsed: { type: 'string', example: '64 MB' },
                heapTotal: { type: 'string', example: '128 MB' },
              },
            },
            queue: {
              type: 'object',
              properties: {
                running: { type: 'integer', example: 1 },
                waiting: { type: 'integer', example: 2 },
              },
            },
            totalJobs: { type: 'integer', example: 5 },
            timestamp: { type: 'string', format: 'date-time' },
          },
        },
        ErrorResponse: {
          type: 'object',
          properties: {
            error: { type: 'string', example: 'html field is required' },
            code: { type: 'integer', example: 400 },
          },
        },
      },
    },
  },
  // Ensure the path resolves correctly from where swagger.js is located
  apis: [path.join(__dirname, 'server.js')],
};

const swaggerSpec = swaggerJsdoc(options);

module.exports = { swaggerSpec };
