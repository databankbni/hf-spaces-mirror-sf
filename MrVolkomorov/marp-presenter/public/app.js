let debounceTimer;
const editor = document.getElementById("ed");
const preview = document.getElementById("pv");
const themeSelect = document.getElementById("ts");
const statusEl = document.getElementById("st");
const slideCountEl = document.getElementById("sc");
const toast = document.getElementById("toast");
const loadingOverlay = document.getElementById("ov");
const loadingText = document.getElementById("olt");

async function render() {
  statusEl.textContent = "⏳ Rendering...";
  const markdown = editor.value;
  const theme = themeSelect.value;
  const slides = markdown.split(/^---$/m).filter(s => s.trim());
  slideCountEl.textContent = slides.length + " slides";
  try {
    const res = await fetch("/api/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ markdown, theme }),
    });
    if (!res.ok) throw new Error("Render failed");
    const data = await res.json();
    const doc = preview.contentDocument;
    doc.open();
    doc.write('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' +
      data.css + 'body{margin:0;padding:0}section{box-shadow:0 4px 20px rgba(0,0,0,0.15);margin:20px auto}</style></head><body>' +
      data.html + '</body></html>');
    doc.close();
    statusEl.textContent = "✅ Ready";
  } catch (err) {
    statusEl.textContent = "❌ Error";
  }
}

function debouncedRender() {
  clearTimeout(debounceTimer);
  statusEl.textContent = "✏️ Typing...";
  debounceTimer = setTimeout(render, 400);
}

async function ex(format) {
  const markdown = editor.value;
  if (!markdown.trim()) { showToast("Type something first!", "error"); return; }
  const names = { pdf: "PDF", pptx: "PPTX", html: "HTML" };
  loadingText.textContent = "Exporting to " + names[format] + "...";
  loadingOverlay.classList.add("show");
  try {
    const res = await fetch("/api/export-" + format, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ markdown, theme: themeSelect.value }),
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.error || "Export failed");
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "presentation." + format;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    showToast("✅ " + names[format] + " ready!", "success");
  } catch (err) {
    showToast("❌ " + err.message, "error");
  } finally {
    loadingOverlay.classList.remove("show");
  }
}

async function loadDemo() {
  try {
    const res = await fetch("/api/demo");
    const data = await res.json();
    editor.value = data.markdown;
    render();
    showToast("📋 Demo loaded", "success");
  } catch {
    showToast("Load error", "error");
  }
}

function clearAll() {
  if (editor.value && !confirm("Clear editor?")) return;
  editor.value = "";
  render();
}

function showToast(msg, type) {
  toast.textContent = msg;
  toast.className = "toast show " + (type || "");
  setTimeout(function() { toast.classList.remove("show"); }, 3000);
}

editor.addEventListener("input", debouncedRender);
themeSelect.addEventListener("change", render);

editor.addEventListener("keydown", function(e) {
  if (e.key === "Tab") {
    e.preventDefault();
    var s = editor.selectionStart, end = editor.selectionEnd;
    editor.value = editor.value.substring(0, s) + "  " + editor.value.substring(end);
    editor.selectionStart = editor.selectionEnd = s + 2;
  }
});

document.addEventListener("keydown", function(e) {
  if ((e.ctrlKey || e.metaKey) && e.key === "s") {
    e.preventDefault();
    ex("pdf");
  }
});

loadDemo();