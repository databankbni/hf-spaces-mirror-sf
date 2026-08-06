// --- Session Guard ---
(function(){
  try {
    var session = JSON.parse(localStorage.getItem('trustify_session') || 'null');
    if (!session) {
      window.location.href = 'login.html?next=' + encodeURIComponent(window.location.pathname.split('/').pop());
    }
  } catch (e) {}
})();

function applyThemeIcon(theme){
    var dark = theme !== 'light';
    var i1 = document.getElementById('themeIcon'), i2 = document.getElementById('themeIconMini'), lbl = document.getElementById('themeLabel');
    if (i1) i1.className = dark ? 'fas fa-moon' : 'fas fa-sun';
    if (i2) i2.className = dark ? 'fas fa-moon' : 'fas fa-sun';
    if (lbl) lbl.textContent = dark ? 'Dark mode' : 'Light mode';
  }
  function toggleTheme(){
    var html = document.documentElement;
    var next = (html.getAttribute('data-theme') || 'dark') === 'dark' ? 'light' : 'dark';
    html.setAttribute('data-theme', next);
    try { localStorage.setItem('trustify_theme', next); } catch(e){}
    applyThemeIcon(next);
  }
  applyThemeIcon(document.documentElement.getAttribute('data-theme') || 'dark');
  
  function toggleSidebar(){
    document.getElementById('sidebar').classList.toggle('open');
    document.getElementById('sidebarScrim').classList.toggle('open');
  }
  
  function timeAgo(ts){
    var s = Math.floor((Date.now() - ts) / 1000);
    if (s < 60) return 'just now';
    if (s < 3600) return Math.floor(s/60) + 'm ago';
    if (s < 86400) return Math.floor(s/3600) + 'h ago';
    return Math.floor(s/86400) + 'd ago';
  }
  function typeIcon(type){ return type === 'image' ? 'fa-image' : type === 'video' ? 'fa-video' : 'fa-newspaper'; }
  function typeLabel(type){ return type === 'image' ? 'Image Forensic' : type === 'video' ? 'Video Deepfake' : 'Text Analysis'; }
  function escapeHtml(s){ var d = document.createElement('div'); d.textContent = s || ''; return d.innerHTML; }
  
  function getHistory(){
    try { return JSON.parse(localStorage.getItem('trustify_history') || '[]'); } catch(e){ return []; }
  }
  
  function renderHistory(){
    var list = document.getElementById('historyList');
    var history = getHistory();
    if (history.length === 0) { list.innerHTML = '<div class="history-empty">No scans yet</div>'; return; }
    list.innerHTML = history.slice(0, 8).map(function(item, idx){
      return '<div class="history-item" onclick="rerun(' + idx + ')">' +
        '<i class="fas ' + typeIcon(item.type) + '"></i>' +
        '<div class="h-meta"><span class="h-label">' + escapeHtml(item.label) + '</span>' +
        '<span class="h-time mono">' + timeAgo(item.ts) + '</span></div></div>';
    }).join('');
  }
  
  function renderCases(){
    var container = document.getElementById('caseList');
    var history = getHistory();
    if (history.length === 0) {
      container.innerHTML = '<div class="empty-state">' +
        '<i class="fas fa-folder-open"></i>' +
        '<h3>No cases on file</h3>' +
        '<p>Run your first verification and it will show up here.</p>' +
        '<a href="index.html">Start a scan</a></div>';
      return;
    }
    container.innerHTML = history.map(function(item, idx){
      var thumb = item.type === 'image' && item.preview
        ? '<img class="case-thumb" src="' + item.preview + '">'
        : '<div class="case-icon"><i class="fas ' + typeIcon(item.type) + '"></i></div>';
      return '<div class="case-card" onclick="rerun(' + idx + ')">' +
        thumb +
        '<div class="case-body">' +
          '<div class="case-title">' + escapeHtml(item.label) + '</div>' +
          '<div class="case-sub">' + typeLabel(item.type).toUpperCase() + ' · ' + timeAgo(item.ts) + '</div>' +
        '</div>' +
        '<i class="fas fa-chevron-right case-chevron"></i>' +
      '</div>';
    }).join('');
  }
  
  function rerun(idx){
    var history = getHistory();
    var item = history[idx];
    if (!item) return;
    try { sessionStorage.setItem('trustify_rerun', JSON.stringify(item)); } catch(e){}
    window.location.href = 'index.html';
  }
  
  function clearHistory(){
    if (!confirm('Clear all case files on this device? This can\u2019t be undone.')) return;
    try { localStorage.removeItem('trustify_history'); } catch(e){}
    renderHistory();
    renderCases();
  }
  
  renderHistory();
  renderCases();