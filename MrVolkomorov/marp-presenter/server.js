const express = require("express");
const { Marp } = require("@marp-team/marp-core");
const path = require("path");
const fs = require("fs");
const { execFile } = require("child_process");
const crypto = require("crypto");

const app = express();
const PORT = process.env.PORT || 7860;

app.use(express.json({ limit: "10mb" }));
app.use(express.static(path.join(__dirname, "public")));

var EXPORTS_DIR = "/tmp/marp/exports";
if (!fs.existsSync(EXPORTS_DIR)) fs.mkdirSync(EXPORTS_DIR, { recursive: true });
app.use("/exports", express.static(EXPORTS_DIR));

// ═══════════════════════════════════════════════════════════
// HARDCODED CSS (for ANY theme — we always apply this)
// ═══════════════════════════════════════════════════════════

var GLOBAL_CSS = [
  "/* @theme default */",
  "section {",
  "  background: #ffffff !important;",
  "  color: #1e293b !important;",
  "  font-family: 'Inter', system-ui, sans-serif !important;",
  "  font-size: 22px !important;",
  "  padding: 40px 60px !important;",
  "  overflow: hidden !important;",
  "}",
  "section.title { background: linear-gradient(135deg, #1e3a8a, #3b82f6) !important; color: #ffffff !important; }",
  "section.title h1 { font-size: 40px !important; font-weight: 800 !important; border-bottom: 4px solid #60a5fa !important; padding-bottom: 16px !important; }",
  "section.title h2 { font-weight: 400 !important; opacity: 0.9 !important; font-size: 24px !important; }",
  "h1 { color: #1e3a8a !important; border-bottom: 2px solid #e2e8f0 !important; padding-bottom: 8px !important; font-size: 28px !important; }",
  "h2 { color: #3b82f6 !important; font-size: 22px !important; }",
  "table { border-collapse: collapse !important; width: 100% !important; font-size: 13px !important; table-layout: fixed !important; word-wrap: break-word !important; }",
  "th { background: #1e3a8a !important; color: #ffffff !important; padding: 8px 10px !important; text-align: left !important; font-weight: 600 !important; }",
  "td { padding: 6px 10px !important; border-bottom: 1px solid #e2e8f0 !important; }",
  "tr:nth-child(even) td { background: #f1f5f9 !important; }",
  "pre { background: #1e293b !important; color: #e2e8f0 !important; border-radius: 8px !important; padding: 12px !important; font-size: 12px !important; }",
  "code { font-family: 'JetBrains Mono', monospace !important; }",
  "blockquote { border-left: 4px solid #3b82f6 !important; padding: 8px 16px !important; background: #eff6ff !important; color: #1e3a8a !important; font-style: italic !important; }"
].join("\n");

// ═══════════════════════════════════════════════════════════
// HTML STRIPPER
// ═══════════════════════════════════════════════════════════

var ALLOWED_TAGS = ["table", "thead", "tbody", "tr", "td", "th", "code", "pre", "em", "strong", "b", "i", "u", "s", "del", "ins", "mark", "sub", "sup", "a", "img", "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "hr"];

function stripHtml(md) {
  var result = "";
  var i = 0;
  var len = md.length;

  while (i < len) {
    if (md[i] === String.fromCharCode(60)) {
      var end = i + 1;
      var tagContent = "";
      while (end < len && md[end] !== String.fromCharCode(62)) {
        tagContent += md[end];
        end++;
      }
      if (end < len) {
        var tagName = "";
        var j = 0;
        if (tagContent[j] === "/") j++;
        while (j < tagContent.length && /[a-zA-Z]/.test(tagContent[j])) {
          tagName += tagContent[j];
          j++;
        }
        if (tagName.toLowerCase() === "br") {
          result += "\n";
        } else if (ALLOWED_TAGS.indexOf(tagName.toLowerCase()) !== -1) {
          result += md.substring(i, end + 1);
        }
        i = end + 1;
      } else {
        result += md[i];
        i++;
      }
    } else {
      result += md[i];
      i++;
    }
  }

  while (result.indexOf("\n\n\n") !== -1) {
    result = result.split("\n\n\n").join("\n\n");
  }
  return result;
}

function stripCssFromBody(md) {
  var lines = md.split("\n");
  var inCodeBlock = false;
  var cleaned = [];
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i];
    var trimmed = line.trim();
    if (trimmed.startsWith("```")) {
      inCodeBlock = !inCodeBlock;
      cleaned.push(line);
      continue;
    }
    if (!inCodeBlock) {
      if (trimmed.indexOf("{") !== -1 || trimmed.indexOf("}") !== -1) continue;
      if (trimmed.match(/^[a-z-]+\s*:\s*.+;$/i)) continue;
    }
    cleaned.push(line);
  }
  return cleaned.join("\n");
}

// ═══════════════════════════════════════════════════════════
// BUILD MARKDOWN WITH INLINE CSS
// ═══════════════════════════════════════════════════════════

function buildMarkdown(markdown) {
  markdown = stripHtml(markdown);

  var trimmedMd = markdown.trimStart();
  if (trimmedMd.startsWith("---")) {
    var rest = trimmedMd.substring(3);
    var endIdx = rest.indexOf("\n---");
    if (endIdx !== -1) {
      var frontmatter = rest.substring(0, endIdx);
      var body = rest.substring(endIdx + 4);
      body = stripCssFromBody(body);
      // Strip theme/style from user's frontmatter
      frontmatter = "";
    }
  }

  // Always apply OUR CSS via inline style: |
  var cssBlock = GLOBAL_CSS.split("\n").map(function(l) { return "  " + l; }).join("\n");
  var fm = "theme: default\nstyle: |\n" + cssBlock;

  if (typeof body === "undefined") {
    var body2 = stripCssFromBody(trimmedMd);
    return "---\n" + fm + "\n---\n" + body2;
  }
  return "---\n" + fm + "\n---\n" + body;
}

// ═══════════════════════════════════════════════════════════
// MARP
// ═══════════════════════════════════════════════════════════

var marp = new Marp({ html: true, math: "mathjax", minifyCSS: true });

// ═══════════════════════════════════════════════════════════
// UTILITIES
// ═══════════════════════════════════════════════════════════

function safeId() { return crypto.randomBytes(8).toString("hex"); }

function runMarpCLI(args, cb) {
  var allArgs = ["--no-stdin"].concat(args);
  execFile("npx", ["@marp-team/marp-cli"].concat(allArgs), {
    timeout: 60000,
    maxBuffer: 50 * 1024 * 1024,
    env: Object.assign({}, process.env, { PUPPETEER_EXECUTABLE_PATH: "/usr/bin/chromium" }),
  }, cb);
}

function scheduleDelete(filePath) {
  setTimeout(function() {
    try { fs.unlinkSync(filePath); } catch (e) {}
  }, 10 * 60 * 1000);
}

// ═══════════════════════════════════════════════════════════
// ROUTES
// ═══════════════════════════════════════════════════════════

app.get("/api/health", function(req, res) {
  res.json({ status: "ok" });
});

app.post("/api/render", function(req, res) {
  try {
    var markdown = req.body.markdown;
    if (!markdown) return res.status(400).json({ error: "Markdown required" });
    var md = buildMarkdown(markdown);
    var result = marp.render(md);
    res.json({ html: result.html, css: result.css });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

function handleExport(req, res, format) {
  var markdown = req.body.markdown;
  var theme = req.body.theme || "(not provided)";
  console.log("=== EXPORT REQUEST ===");
  console.log("Theme received:", theme);
  console.log("Markdown length:", markdown ? markdown.length : 0);

  if (!markdown) return res.status(400).json({ error: "Markdown required" });

  var id = safeId();
  var inFile = "/tmp/marp/" + id + ".md";
  var outFile = "/tmp/marp/" + id + "." + format;
  var exportFile = EXPORTS_DIR + "/" + id + "." + format;

  var md = buildMarkdown(markdown);
  console.log("Generated markdown first 300 chars:");
  console.log(md.substring(0, 300));
  fs.writeFileSync(inFile, md);

  var cliArgs = ["--" + format, "--allow-local-files", "-o", outFile, inFile];
  console.log("CLI command: npx @marp-team/marp-cli " + cliArgs.join(" "));

  runMarpCLI(cliArgs, function(err) {
    if (err) {
      console.log("CLI ERROR:", err.message);
      return res.status(500).json({ error: err.message });
    }
    console.log("CLI SUCCESS");
    try {
      fs.copyFileSync(outFile, exportFile);
      fs.unlinkSync(outFile);
    } catch (e) {
      return res.status(500).json({ error: "Failed to save: " + e.message });
    }
    try { fs.unlinkSync(inFile); } catch (e) {}
    scheduleDelete(exportFile);
    var downloadUrl = req.protocol + "://" + req.get("host") + "/exports/" + id + "." + format;
    res.json({ url: downloadUrl, format: format, expiresIn: "10 minutes" });
  });
}

app.post("/api/export-pdf", function(req, res) { handleExport(req, res, "pdf"); });
app.post("/api/export-pptx", function(req, res) { handleExport(req, res, "pptx"); });
app.post("/api/export-html", function(req, res) { handleExport(req, res, "html"); });

app.get("/api/demo", function(req, res) {
  res.json({
    markdown: [
      "# Marp Presenter",
      "## Free presentations on Hugging Face",
      "",
      "---",
      "",
      "# Features",
      "",
      "- Markdown to beautiful slides",
      "- Export to PDF PPTX HTML",
      "- 7 themes",
      "- Completely free"
    ].join("\n")
  });
});

app.get("*", function(req, res) {
  res.sendFile(path.join(__dirname, "public", "index.html"));
});

app.listen(PORT, "0.0.0.0", function() {
  console.log("Marp Presenter running on port " + PORT);
});