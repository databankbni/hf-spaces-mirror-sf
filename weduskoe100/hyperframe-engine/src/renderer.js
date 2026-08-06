'use strict';

const { exec } = require('child_process');
const path = require('path');
const fs = require('fs');

// ─── Constants ────────────────────────────────────────────────────────────────
const TEMP_BASE_DIR = path.join(__dirname, '../temp');

// Ensure base temp directory exists
if (!fs.existsSync(TEMP_BASE_DIR)) {
  fs.mkdirSync(TEMP_BASE_DIR, { recursive: true });
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

/** Hapus HTML comment dari string HTML — aman untuk atribut src/href */
function stripHtmlComments(html) {
  return html.replace(/<!--[\s\S]*?-->/g, '');
}

/** Hapus JS comment dari konten <script>.
 *  Tidak menghapus // yang ada di dalam string URL seperti "//cdn..." atau "https://..."
 *  Negative lookbehind: skip jika didahului oleh :  "  '  `
 */
function stripJsComments(code) {
  return code
    .replace(/\/\*[\s\S]*?\*\//g, '')            // /* block comment */
    .replace(/(?<!:|"|'|`)\/\/[^\n]*/g, '');      // // single-line (skip URLs di dalam string)
}

function rewriteLocalAssets(html, assetFilenames, jobId, tempBaseDir) {
  let finalHtml = html;
  
  if (!assetFilenames || !Array.isArray(assetFilenames) || assetFilenames.length === 0) return finalHtml;

  const PORT = process.env.PORT || 7860;

  for (const filename of assetFilenames) {
    const localUrl = `http://127.0.0.1:${PORT}/temp/${jobId}/assets/${filename}`;
    const escapedFilename = filename.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const attrRegex = new RegExp(`(src|href)=["']([^"']*?\\/)?${escapedFilename}["']`, 'gi');
    
    const previousHtml = finalHtml;
    finalHtml = finalHtml.replace(attrRegex, `$1="${localUrl}"`);
    
    if (previousHtml !== finalHtml) {
      console.log(`[Rewrite] Berhasil menimpa URL untuk aset: ${filename}`);
    } else {
      console.log(`[Rewrite] GAGAL/TIDAK DITEMUKAN URL untuk aset: ${filename}`);
    }
  }

  // GSAP stripper dihapus: tidak boleh menghapus tag GSAP dari HTML user
  // karena GSAP dari CDN dibutuhkan agar animasi berjalan di headless browser.

  return finalHtml;
}

// ─── Main Render Pipeline: HTML → MP4 (via Hyperframes CLI) ───────────────────
async function renderHtmlToVideo({ html, duration, fps, width, height, outputPath, jobId, jobs, assets = [] }) {
  let finalHtml = stripHtmlComments(html);
  const PORT = process.env.PORT || 7860;

  // 1. Buat folder temp lebih awal agar kita bisa menulis file-file eksternal (js) ke dalamnya
  const jobTempDir = path.join(TEMP_BASE_DIR, jobId);
  if (!fs.existsSync(jobTempDir)) {
    fs.mkdirSync(jobTempDir, { recursive: true });
  }

  // Tulis ulang URL di HTML agar mengarah ke localhost file yang baru saja di-upload
  finalHtml = rewriteLocalAssets(finalHtml, assets, jobId, TEMP_BASE_DIR);

  // Ambil compositionId jika ada
  const compIdMatch = finalHtml.match(/data-composition-id=["']([^"']+)["']/);
  let compId = compIdMatch ? compIdMatch[1] : 'main';

  // [PENTING] Hyperframes CLI secara default mencari root composition bernama "main".
  // Jika user menggunakan nama lain (misal "creative-bulb"), Hyperframes akan menganggapnya
  // sebagai sub-composition dan menunggu "main" muncul sampai akhirnya TIMEOUT 45 detik.
  // Solusi paling aman: kita paksa ubah nama komposisi user menjadi "main".
  if (compId !== 'main') {
    const attrRegex = new RegExp(`data-composition-id=["']${compId}["']`, 'gi');
    finalHtml = finalHtml.replace(attrRegex, `data-composition-id="main"`);
    
    const bracketRegex = new RegExp(`\\[["']${compId}["']\\]`, 'gi');
    finalHtml = finalHtml.replace(bracketRegex, `["main"]`);
    
    compId = 'main'; // Sesuaikan id untuk poller __hf_ready
  }

  // Jika tidak ada data-composition-id sama sekali, kita inject ke <body>
  if (!compIdMatch) {
    if (/<body\b[^>]*>/i.test(finalHtml)) {
      finalHtml = finalHtml.replace(/<body\b([^>]*)>/i, `<body data-composition-id="main"$1>`);
    } else {
      finalHtml = `<body data-composition-id="main">\n${finalHtml}\n</body>`;
    }
  }

  if (!finalHtml.includes('data-duration=')) {
    finalHtml = finalHtml.replace(/data-composition-id="([^"]+)"/, `data-composition-id="$1" data-duration="${duration}"`);
  }
  if (!finalHtml.includes('data-width=')) {
    finalHtml = finalHtml.replace(/data-composition-id="([^"]+)"/, `data-composition-id="$1" data-width="${width}"`);
  }
  if (!finalHtml.includes('data-height=')) {
    finalHtml = finalHtml.replace(/data-composition-id="([^"]+)"/, `data-composition-id="$1" data-height="${height}"`);
  }
  if (!finalHtml.includes('data-fps=')) {
    finalHtml = finalHtml.replace(/data-composition-id="([^"]+)"/, `data-composition-id="$1" data-fps="${fps}"`);
  }
  // Inject data-start="0" secara otomatis, karena Hyperframes TIDAK AKAN memulai playback jika ini tidak ada!
  if (!finalHtml.includes('data-start=')) {
    finalHtml = finalHtml.replace(/data-composition-id="([^"]+)"/, `data-composition-id="$1" data-start="0"`);
  }

  // 2. Ekstrak Semua Inline Script ke Eksternal (Bypass Total Bug Linter Hyperframes)
  // Linter Hyperframes sangat agresif dan sering memotong kode valid (menghasilkan "Unexpected end of input").
  // Jika script dianggap error, Hyperframes akan mengabaikannya, menyebabkan "no GSAP tweens" & timeout.
  // Solusi: Ekstrak script inline ke file .js eksternal dan panggil via <script src="...">.
  const assetsDir = path.join(jobTempDir, 'assets');
  if (!fs.existsSync(assetsDir)) {
    fs.mkdirSync(assetsDir, { recursive: true });
  }

  let scriptIndex = 0;
  finalHtml = finalHtml.replace(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi, (match, attrs, scriptContent) => {
    if (/src\s*=/i.test(attrs) || !scriptContent.trim()) {
      return match; // Biarkan script eksternal
    }
    
    scriptIndex++;
    const scriptFilename = `inline_${scriptIndex}.js`;
    const scriptPath = path.join(assetsDir, scriptFilename);
    fs.writeFileSync(scriptPath, stripJsComments(scriptContent), 'utf8');
    
    const localUrl = `http://127.0.0.1:${PORT}/temp/${jobId}/assets/${scriptFilename}`;
    return `<script ${attrs} src="${localUrl}"></script>`;
  });

  // 3. Inject __hf_ready poller dan Dummy Registry
  // Karena script user sudah kita keluarkan ke file eksternal, linter Hyperframes akan 
  // mengeluh "missing_timeline_registry" karena dia tidak melihat deklarasi timeline.
  // Kita harus melempar "tulang" (dummy) ke linter agar dia diam dan menganggap scriptnya valid.
  if (!finalHtml.includes('__hf_ready')) {
    const readyScriptContent = `
(function(){
  window.__timelines = window.__timelines || {};
  var id = "${compId}";
  var t = setInterval(function(){
    if (window.__timelines[id] && document.readyState === 'complete') {
      clearInterval(t);
      window.__hf_ready = true;
      window.__renderReady = true;
    }
  }, 50);
  window.addEventListener('load', function() {
    setTimeout(function() { clearInterval(t); window.__hf_ready = true; window.__renderReady = true; }, 3000);
  });
})();
`;

    const pollerFilename = `poller.js`;
    const pollerPath = path.join(assetsDir, pollerFilename);
    fs.writeFileSync(pollerPath, readyScriptContent, 'utf8');
    const pollerUrl = `http://127.0.0.1:${PORT}/temp/${jobId}/assets/${pollerFilename}`;
    
    // Ini adalah script INLINE yang akan "mengelabui" linter Hyperframes.
    // Linter hanya peduli teks statis "window.__timelines[XXX] = ". 
    // Kita gunakan syntax paling primitif (var) agar linter tua ini tidak error.
    const dummyRegistryTag = `
<script>
  window.__timelines = window.__timelines || {};
  window.__timelines["${compId}"] = window.__timelines["${compId}"] || null;
  /* LINTER BAIT — harus inline agar Hyperframes mendeteksi GSAP dan masuk GSAP mode */
  document.addEventListener('DOMContentLoaded', function() {
    if (typeof gsap !== 'undefined') {
      if (!document.getElementById('__hf_linter_dummy')) {
        var el = document.createElement('div');
        el.id = '__hf_linter_dummy';
        el.style.cssText = 'position:fixed;width:1px;height:1px;opacity:0;top:-9999px;left:-9999px;pointer-events:none;';
        document.body.appendChild(el);
        gsap.to(el, { opacity: 0, duration: 9999, ease: 'none' });
      }
      setTimeout(function() {
        if (!window.__timelines["${compId}"]) {
          window.__timelines["${compId}"] = gsap.globalTimeline;
        }
      }, 0);
    }
  });
</script>
<script src="${pollerUrl}"></script>`;

    if (/<\/head>/i.test(finalHtml)) {
      finalHtml = finalHtml.replace(/<\/head>/i, () => dummyRegistryTag + '\n</head>');
    } else {
      finalHtml = dummyRegistryTag + '\n' + finalHtml;
    }
  }

  // 4. Simpan string HTML tersebut ke dalam file index.html
  const tempHtmlPath = path.join(jobTempDir, 'index.html');
  fs.writeFileSync(tempHtmlPath, finalHtml, 'utf8');

  console.log(`[Hyperframes] Job ${jobId} | ${width}x${height} @ ${fps}fps | ${duration}s`);
  const jobStore = jobs.get(jobId);

  // 5. Eksekusi menggunakan CLI bawaan Hyperframes
  return new Promise((resolve, reject) => {
    if (jobStore) jobStore.progress = 10;

    // Jalankan tanpa flag --docker karena di Hugging Face Spaces kita sudah berada di dalam Docker
    const fpsValue = [24, 30, 60].includes(fps) ? fps : 30;
    const cmd = `npx hyperframes render -c index.html -o "${outputPath}" --fps ${fpsValue}`;
    
    exec(cmd, { cwd: jobTempDir }, (error, stdout, stderr) => {
      if (error) {
        console.error(`[Hyperframes] Job ${jobId} failed:`, error.message);
        console.error(stderr);
        reject(error);
      } else {
        if (jobStore) jobStore.progress = 100;
        console.log(`[Hyperframes] Job ${jobId} completed ✓`);
        console.log(stdout);
        resolve();
      }
      
      // Selalu cleanup folder temp
      try {
        if (fs.existsSync(jobTempDir)) {
          fs.rmSync(jobTempDir, { recursive: true, force: true });
          console.log(`[Hyperframes] Temp directory cleaned: ${jobTempDir}`);
        }
      } catch (e) {
        console.warn(`[Hyperframes] Failed to clean temp dir: ${e.message}`);
      }
    });
  });
}

// ─── Delete Files for a Specific Job ─────────────────────────────────────────
function deleteJobFiles(jobId, rendersDir) {
  const results = { deleted: [], errors: [] };

  // Delete MP4
  const mp4Path = path.join(rendersDir, `${jobId}.mp4`);
  if (fs.existsSync(mp4Path)) {
    try {
      fs.unlinkSync(mp4Path);
      results.deleted.push(mp4Path);
    } catch (e) {
      results.errors.push(`MP4: ${e.message}`);
    }
  }

  // Delete leftover job temp directory if any
  const jobTempDir = path.join(TEMP_BASE_DIR, jobId);
  if (fs.existsSync(jobTempDir)) {
    try {
      fs.rmSync(jobTempDir, { recursive: true, force: true });
      results.deleted.push(jobTempDir);
    } catch (e) {
      results.errors.push(`Temp Dir: ${e.message}`);
    }
  }

  return results;
}

// ─── Render Pipeline for Raw Code ──────────────────────────────────────────────
async function renderCodeToVideo({ html, css, jsScripts, duration, fps, width, height, outputPath, jobId, jobs, assets = [] }) {
  const PORT = process.env.PORT || 7860;
  
  // 1. Prepare temp directory
  const jobTempDir = path.join(TEMP_BASE_DIR, jobId);
  if (!fs.existsSync(jobTempDir)) {
    fs.mkdirSync(jobTempDir, { recursive: true });
  }

  // 2. Process assets: build <script src> tags for .js uploads and <link> tags for .css uploads
  let assetTags = '';
  for (const filename of assets) {
    const localUrl = `http://127.0.0.1:${PORT}/temp/${jobId}/assets/${filename}`;
    if (filename.toLowerCase().endsWith('.js')) {
      assetTags += `<script src="${localUrl}"></script>\n`;
    } else if (filename.toLowerCase().endsWith('.css')) {
      assetTags += `<link rel="stylesheet" href="${localUrl}">\n`;
    }
  }

  // 3. Process the user's HTML payload (strip comments first, then rewrite asset paths)
  let processedHtml = stripHtmlComments(html);
  for (const filename of assets) {
    const localUrl = `http://127.0.0.1:${PORT}/temp/${jobId}/assets/${filename}`;
    const escapedFilename = filename.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const attrRegex = new RegExp(`(src|href)=["']([^"']*?\\/)?${escapedFilename}["']`, 'gi');
    processedHtml = processedHtml.replace(attrRegex, `$1="${localUrl}"`);
  }

  // 4. Combine multiple inline JS scripts into script tags
  let inlineJsTags = '';
  if (jsScripts && jsScripts.length > 0) {
    for (const [index, scriptContent] of jsScripts.entries()) {
      inlineJsTags += `<script>\n${stripJsComments(scriptContent)}\n</script>\n`;
    }
  }

  // 5. Construct the final perfect HTML document
  const finalHtml = `<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    ${css || ''}
  </style>
  ${assetTags}
</head>
<body data-composition-id="main" data-duration="${duration}" data-fps="${fps}" data-width="${width}" data-height="${height}" data-start="0">
  ${processedHtml}

  <!-- Linter bait inline + Poller — gsap.to() harus ada di inline script agar linter mendeteksi GSAP -->
  <script>
    window.__timelines = window.__timelines || {};
    /* LINTER BAIT: gsap.to pada elemen DOM nyata, wajib inline agar Hyperframes masuk GSAP mode */
    document.addEventListener('DOMContentLoaded', function() {
      if (typeof gsap !== 'undefined') {
        if (!document.getElementById('__hf_linter_dummy')) {
          var el = document.createElement('div');
          el.id = '__hf_linter_dummy';
          el.style.cssText = 'position:fixed;width:1px;height:1px;opacity:0;top:-9999px;left:-9999px;pointer-events:none;';
          document.body.appendChild(el);
          gsap.to(el, { opacity: 0, duration: 9999, ease: 'none' });
        }
        setTimeout(function() {
          if (!window.__timelines["main"]) {
            window.__timelines["main"] = gsap.globalTimeline;
          }
        }, 0);
      }
    });
    (function(){
      var t = setInterval(function(){
        if (window.__timelines["main"] && document.readyState === 'complete') {
          clearInterval(t);
          window.__hf_ready = true;
          window.__renderReady = true;
        }
      }, 50);
      window.addEventListener('load', function() {
        setTimeout(function() { clearInterval(t); window.__hf_ready = true; window.__renderReady = true; }, 3000);
      });
    })();
  </script>

  <!-- User's Inline Animation Logic -->
  ${inlineJsTags}
</body>
</html>`;

  // 6. Save the constructed HTML
  const tempHtmlPath = path.join(jobTempDir, 'index.html');
  fs.writeFileSync(tempHtmlPath, finalHtml, 'utf8');

  console.log(`[Hyperframes] Job ${jobId} (Code) | ${width}x${height} @ ${fps}fps | ${duration}s`);
  const jobStore = jobs.get(jobId);

  // 7. Execute CLI
  return new Promise((resolve, reject) => {
    if (jobStore) jobStore.progress = 10;

    const fpsValue = [24, 30, 60].includes(fps) ? fps : 30;
    const cmd = `npx hyperframes render -c index.html -o "${outputPath}" --fps ${fpsValue}`;
    
    exec(cmd, { cwd: jobTempDir }, (error, stdout, stderr) => {
      if (error) {
        console.error(`[Hyperframes] Job ${jobId} failed:`, error.message);
        console.error(stderr);
        reject(error);
      } else {
        if (jobStore) jobStore.progress = 100;
        console.log(`[Hyperframes] Job ${jobId} completed ✓`);
        resolve();
      }
      
      try {
        if (fs.existsSync(jobTempDir)) {
          fs.rmSync(jobTempDir, { recursive: true, force: true });
          console.log(`[Hyperframes] Temp directory cleaned: ${jobTempDir}`);
        }
      } catch (e) {
        console.warn(`[Hyperframes] Failed to clean temp dir: ${e.message}`);
      }
    });
  });
}

module.exports = { renderHtmlToVideo, renderCodeToVideo, deleteJobFiles };
