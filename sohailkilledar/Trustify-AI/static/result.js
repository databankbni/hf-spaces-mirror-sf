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
  function escapeHtml(s){ var d = document.createElement('div'); d.textContent = s || ''; return d.innerHTML; }
  function getHistory(){ try { return JSON.parse(localStorage.getItem('trustify_history') || '[]'); } catch(e){ return []; } }
  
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
  function rerun(idx){
    var history = getHistory();
    var item = history[idx];
    if (!item) return;
    try { sessionStorage.setItem('trustify_rerun', JSON.stringify(item)); } catch(e){}
    window.location.href = 'index.html';
  }
  
  // Cosmetic case ID, generated client-side from the current date
  (function(){
    var el = document.getElementById('caseId');
    if (!el) return;
    var d = new Date();
    var pad = function(n){ return String(n).padStart(2, '0'); };
    var datePart = String(d.getFullYear()).slice(2) + pad(d.getMonth() + 1) + pad(d.getDate());
    var rand = Math.floor(1000 + Math.random() * 9000);
    el.textContent = 'CASE #TR-' + datePart + '-' + rand;
  })();
  
  renderHistory();
  