/**
 * Ishi Labo 石LABO — static site server (zero dependency, Node 22).
 *
 * Serves public/ on PORT (7860 on Hugging Face Spaces) and adds a small
 * quote-request API so the site's form actually records enquiries instead of
 * only showing a thank-you panel.
 *
 *   GET  /healthz             liveness
 *   POST /api/quote           store a quote request (JSON body)
 *   GET  /api/quote/recent    read stored requests (requires ?token=CONTACT_TOKEN)
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.join(__dirname, 'public');
const PORT = Number(process.env.PORT || 7860);
const DATA_DIR = process.env.DATA_DIR || path.join(__dirname, 'data');
const QUOTES_FILE = path.join(DATA_DIR, 'quotes.ndjson');
const CONTACT_TOKEN = process.env.CONTACT_TOKEN || '';
const STARTED = Date.now();

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.txt': 'text/plain; charset=utf-8',
  '.xml': 'application/xml; charset=utf-8',
  '.woff2': 'font/woff2',
  '.pdf': 'application/pdf',
};

/* Imagery is self-hosted; the page still pulls Google Fonts and an embedded Google map. */
const CSP = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' https://fonts.gstatic.com data:",
  "img-src 'self' data: https://*.googleusercontent.com",
  "connect-src 'self'",
  "frame-src https://www.google.com https://maps.google.com",
  "base-uri 'self'",
  "form-action 'self'",
  /* The Space is rendered inside an iframe on huggingface.co — allow that, nothing else. */
  "frame-ancestors 'self' https://huggingface.co https://*.hf.space",
].join('; ');

function securityHeaders(res) {
  res.setHeader('Content-Security-Policy', CSP);
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
}

function json(res, code, body) {
  const payload = JSON.stringify(body);
  res.writeHead(code, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(payload),
    'Cache-Control': 'no-store',
  });
  res.end(payload);
}

function readBody(req, limit = 64 * 1024) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', (c) => {
      size += c.length;
      if (size > limit) {
        reject(new Error('payload too large'));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

const str = (v, max) => String(v == null ? '' : v).trim().slice(0, max);

function saveQuote(entry) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  fs.appendFileSync(QUOTES_FILE, JSON.stringify(entry) + '\n', 'utf8');
}

const PHOTO_EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/heic': 'heic' };
const MAX_PHOTOS = 4;
const MAX_PHOTO_BYTES = 8 * 1024 * 1024;

/** Decode the client's data: URLs onto disk. Returns the stored file names. */
function savePhotos(id, list) {
  if (!Array.isArray(list) || !list.length) return [];
  const dir = path.join(DATA_DIR, 'photos');
  fs.mkdirSync(dir, { recursive: true });
  const saved = [];
  for (const item of list.slice(0, MAX_PHOTOS)) {
    const m = /^data:(image\/[a-z+]+);base64,([A-Za-z0-9+/=]+)$/.exec(String(item && item.data || ''));
    if (!m) continue;
    const buf = Buffer.from(m[2], 'base64');
    if (!buf.length || buf.length > MAX_PHOTO_BYTES) continue;
    const file = `${id}-${saved.length + 1}.${PHOTO_EXT[m[1]] || 'bin'}`;
    fs.writeFileSync(path.join(dir, file), buf);
    saved.push(file);
  }
  return saved;
}

function recentQuotes(limit) {
  if (!fs.existsSync(QUOTES_FILE)) return [];
  return fs
    .readFileSync(QUOTES_FILE, 'utf8')
    .split('\n')
    .filter(Boolean)
    .slice(-limit)
    .reverse()
    .map((line) => {
      try {
        return JSON.parse(line);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
}

function serveStatic(req, res, pathname) {
  let rel = decodeURIComponent(pathname);
  if (rel.endsWith('/')) rel += 'index.html';
  const filePath = path.join(PUBLIC_DIR, path.normalize(rel));
  /* Never let a crafted path escape public/. */
  if (!filePath.startsWith(PUBLIC_DIR + path.sep) && filePath !== PUBLIC_DIR) {
    res.writeHead(403).end('Forbidden');
    return;
  }
  fs.stat(filePath, (err, st) => {
    if (err || !st.isFile()) {
      /* Single-page site: anything unknown falls back to the homepage. */
      const home = path.join(PUBLIC_DIR, 'index.html');
      fs.readFile(home, (e2, buf) => {
        if (e2) return res.writeHead(404).end('Not found');
        securityHeaders(res);
        res.writeHead(404, {
          'Content-Type': MIME['.html'],
          'Cache-Control': 'no-cache',
        });
        res.end(buf);
      });
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    const isHtml = ext === '.html';
    securityHeaders(res);
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Content-Length': st.size,
      'Cache-Control': isHtml ? 'no-cache' : 'public, max-age=604800',
      'Last-Modified': st.mtime.toUTCString(),
    });
    if (req.method === 'HEAD') return res.end();
    fs.createReadStream(filePath).pipe(res);
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const { pathname } = url;

  if (pathname === '/healthz') {
    return json(res, 200, {
      ok: true,
      app: 'ishilabo',
      uptime_s: Math.round((Date.now() - STARTED) / 1000),
      quotes_enabled: true,
      quotes_readable: Boolean(CONTACT_TOKEN),
    });
  }

  if (pathname === '/api/quote' && req.method === 'POST') {
    let data;
    try {
      /* Photos arrive as downscaled data: URLs inside the JSON body. */
      data = JSON.parse(await readBody(req, 24 * 1024 * 1024) || '{}');
    } catch {
      return json(res, 400, { ok: false, error: 'invalid_body' });
    }
    const name = str(data.name, 120);
    const email = str(data.email, 200);
    const message = str(data.message, 5000);
    if (!name || !message || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return json(res, 400, { ok: false, error: 'validation_failed' });
    }
    const id = `q_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
    let photos = [];
    try {
      photos = savePhotos(id, data.photos);
    } catch (e) {
      console.error('[quote] photo save failed:', e.message);
    }
    const entry = {
      id,
      at: new Date().toISOString(),
      name,
      email,
      company: str(data.company, 160),
      phone: str(data.phone, 60),
      trouble: str(data.trouble, 160),
      stone: str(data.stone, 120),
      place: str(data.place, 120),
      area: str(data.area, 80),
      plan: str(data.plan, 120),
      service: str(data.service, 160),
      message,
      photos,
      lang: str(data.lang, 8) || 'en',
      ua: str(req.headers['user-agent'], 300),
    };
    try {
      saveQuote(entry);
    } catch (e) {
      console.error('[quote] save failed:', e.message);
      return json(res, 500, { ok: false, error: 'save_failed' });
    }
    console.log(
      `[quote] ${entry.id} ${entry.name} <${entry.email}> — ${entry.trouble || entry.service || 'n/a'}` +
        ` · ${entry.plan || 'no plan'} · ${photos.length} photo(s)`
    );
    return json(res, 200, { ok: true, id: entry.id, photos: photos.length });
  }

  if (pathname === '/api/quote/recent' && req.method === 'GET') {
    if (!CONTACT_TOKEN || url.searchParams.get('token') !== CONTACT_TOKEN) {
      return json(res, 401, { ok: false, error: 'unauthorized' });
    }
    const limit = Math.min(Number(url.searchParams.get('limit')) || 50, 500);
    return json(res, 200, { ok: true, items: recentQuotes(limit) });
  }

  if (pathname.startsWith('/api/quote/photo/') && req.method === 'GET') {
    if (!CONTACT_TOKEN || url.searchParams.get('token') !== CONTACT_TOKEN) {
      return json(res, 401, { ok: false, error: 'unauthorized' });
    }
    const name = path.basename(decodeURIComponent(pathname.slice('/api/quote/photo/'.length)));
    const file = path.join(DATA_DIR, 'photos', name);
    if (!fs.existsSync(file)) return json(res, 404, { ok: false, error: 'not_found' });
    const ext = path.extname(file).toLowerCase();
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Cache-Control': 'no-store',
    });
    return fs.createReadStream(file).pipe(res);
  }

  if (req.method !== 'GET' && req.method !== 'HEAD') {
    return json(res, 405, { ok: false, error: 'method_not_allowed' });
  }

  serveStatic(req, res, pathname === '/' ? '/index.html' : pathname);
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`Ishi Labo site listening on http://0.0.0.0:${PORT}`);
});

process.on('SIGTERM', () => server.close(() => process.exit(0)));
