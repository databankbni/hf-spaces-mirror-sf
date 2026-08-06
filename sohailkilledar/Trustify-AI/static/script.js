// --- Session Guard & Profile Loader ---
document.addEventListener('DOMContentLoaded', function() {
    try {
      var session = JSON.parse(localStorage.getItem('trustify_session') || 'null');
      
      // Redirect to login if unauthenticated
      if (!session) {
        window.location.href = 'login.html';
        return;
      }
  
      var profileWidget = document.getElementById('userProfileWidget');
      if (profileWidget) {
        profileWidget.style.display = 'flex';
        
        var nameEl = document.getElementById('userName');
        var emailEl = document.getElementById('userEmail');
        var dpEl = document.getElementById('userDp');
  
        if (nameEl) nameEl.textContent = session.name || session.email || 'User';
        if (emailEl) emailEl.textContent = session.email || (session.type === 'guest' ? 'Guest Mode' : '');
  
        if (dpEl) {
           
            dpEl.onerror = function() {
              dpEl.src = 'https://www.gravatar.com/avatar/00000000000000000000000000000000?d=mp&f=y';
            };
    
            if (session.type === 'google' && session.picture) {
              dpEl.src = session.picture;
            } else {
              dpEl.src = 'https://www.gravatar.com/avatar/00000000000000000000000000000000?d=mp&f=y';
            }
          }
      }
    } catch (e) {
      console.error('Session load error:', e);
    }
  });
  
  function logoutUser() {
    try {
      localStorage.removeItem('trustify_session');
    } catch(e) {}
    window.location.href = 'login.html';
  }
  
  /* ---------- THEME ---------- */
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
    
    /* ---------- SIDEBAR (mobile) ---------- */
    function toggleSidebar(){
      document.getElementById('sidebar').classList.toggle('open');
      document.getElementById('sidebarScrim').classList.toggle('open');
    }
    
    /* ---------- HISTORY ---------- */
    function timeAgo(ts){
      var s = Math.floor((Date.now() - ts) / 1000);
      if (s < 60) return 'just now';
      if (s < 3600) return Math.floor(s/60) + 'm ago';
      if (s < 86400) return Math.floor(s/3600) + 'h ago';
      return Math.floor(s/86400) + 'd ago';
    }
    function typeIcon(type){
      return type === 'image' ? 'fa-image' : type === 'video' ? 'fa-video' : 'fa-newspaper';
    }
    function renderHistory(){
      var list = document.getElementById('historyList');
      if (!list) return;
      var history = [];
      try { history = JSON.parse(localStorage.getItem('trustify_history') || '[]'); } catch(e){}
      if (history.length === 0) {
        list.innerHTML = '<div class="history-empty">No scans yet</div>';
        return;
      }
      list.innerHTML = history.map(function(item, idx){
        return '<div class="history-item" onclick="rerun(' + idx + ')">' +
          '<i class="fas ' + typeIcon(item.type) + '"></i>' +
          '<div class="h-meta"><span class="h-label">' + escapeHtml(item.label) + '</span>' +
          '<span class="h-time mono">' + timeAgo(item.ts) + '</span></div></div>';
      }).join('');
    }
    function escapeHtml(s){
      var d = document.createElement('div'); d.textContent = s; return d.innerHTML;
    }
    function rerun(idx){
      var history = [];
      try { history = JSON.parse(localStorage.getItem('trustify_history') || '[]'); } catch(e){}
      var item = history[idx];
      if (!item) return;
      try { sessionStorage.setItem('trustify_rerun', JSON.stringify(item)); } catch(e){}
      if (window.location.pathname.endsWith('index.html') || window.location.pathname === '/' || window.location.pathname.endsWith('/')) {
        applyRerun();
      } else {
        window.location.href = 'index.html';
      }
    }
    function applyRerun(){
      var raw = null;
      try { raw = sessionStorage.getItem('trustify_rerun'); } catch(e){}
      if (!raw) return;
      try { sessionStorage.removeItem('trustify_rerun'); } catch(e){}
      var item = JSON.parse(raw);
      selectType(item.type);
      if (item.type === 'text') {
        document.getElementById('text').value = item.fullText || '';
      } else if (item.type === 'image' && item.preview) {
        fetch(item.preview).then(function(r){ return r.blob(); }).then(function(blob){
          var file = new File([blob], 'reattached-image.png', { type: blob.type || 'image/png' });
          var dt = new DataTransfer(); dt.items.add(file);
          var input = document.getElementById('file');
          input.files = dt.files;
          handleImageUpload({ target: { files: dt.files } });
        });
      } else if (item.type === 'video') {
        document.getElementById('dropzoneHint').textContent = 'Video files aren\u2019t stored between sessions \u2014 reattach the clip to re-run this scan.';
      }
    }
    
    /* ---------- SCAN TYPE ---------- */
    function selectType(type){
      document.getElementById('type').value = type;
      document.querySelectorAll('.scan-tab').forEach(function(t){ t.classList.toggle('active', t.dataset.type === type); });
      var textArea = document.getElementById('text');
      var dropzone = document.getElementById('dropzone');
      var previewContainer = document.getElementById('imagePreviewContainer');
      var fileInput = document.getElementById('file');
      var hint = document.getElementById('dropzoneHint');
      var dzText = document.getElementById('dropzoneText');
    
      fileInput.value = '';
      previewContainer.style.display = 'none';
      document.getElementById('fileChip').textContent = '';
    
      if (type === 'image' || type === 'video') {
        textArea.style.display = 'none';
        dropzone.style.display = 'block';
        dzText.textContent = 'Click to upload, or drag & drop';
        hint.textContent = type === 'image' ? 'PNG or JPG, up to 10MB' : 'MP4 or MOV, up to 50MB';
        fileInput.accept = type === 'image' ? 'image/*' : 'video/*';
      } else {
        textArea.style.display = 'block';
        dropzone.style.display = 'none';
      }
    }
    
    function handleImageUpload(event){
      var file = event.target.files[0];
      if (!file) return;
      document.getElementById('fileChip').textContent = file.name;
      var previewContainer = document.getElementById('imagePreviewContainer');
      var preview = document.getElementById('imagePreview');
      if (file.type.startsWith('video/')) {
        preview.outerHTML = '<video id="imagePreview" class="image-preview" controls></video>';
        preview = document.getElementById('imagePreview');
      }
      var url = URL.createObjectURL(file);
      preview.src = url;
      preview.style.display = 'block';
      previewContainer.style.display = 'block';
    }
    document.getElementById('file').addEventListener('change', handleImageUpload);
    
    /* ---------- DRAG & DROP ---------- */
    var dz = document.getElementById('dropzone');
    dz.addEventListener('dragover', function(e){ e.preventDefault(); dz.classList.add('drag'); });
    dz.addEventListener('dragleave', function(){ dz.classList.remove('drag'); });
    dz.addEventListener('drop', function(e){
      e.preventDefault(); dz.classList.remove('drag');
      var dt = e.dataTransfer;
      if (dt.files.length) {
        document.getElementById('file').files = dt.files;
        handleImageUpload({ target: { files: dt.files } });
      }
    });
    
    /* ---------- SUBMIT ---------- */
    document.getElementById('verifyForm').addEventListener('submit', function(e){
      var text = document.getElementById('text').value.trim();
      var type = document.getElementById('type').value;
      var fileInput = document.getElementById('file');
      var hasFile = fileInput.files && fileInput.files[0];
      var errorEl = document.getElementById('formError');
    
      if ((type === 'text' && text === '') || ((type === 'image' || type === 'video') && !hasFile)) {
        e.preventDefault();
        errorEl.style.display = 'block';
        return;
      }
      errorEl.style.display = 'none';
    
      // Save to history
      var history = [];
      try { history = JSON.parse(localStorage.getItem('trustify_history') || '[]'); } catch(err){}
      var entry = { type: type, ts: Date.now() };
      if (type === 'text') {
        entry.label = text.length > 42 ? text.substring(0, 42) + '…' : text;
        entry.fullText = text;
      } else if (type === 'image') {
        entry.label = 'Image scan · ' + hasFile.name;
        if (hasFile.size < 1.5 * 1024 * 1024) {
          // best-effort inline preview capture; submission proceeds regardless
        }
      } else {
        entry.label = 'Video scan · ' + hasFile.name;
      }
      history.unshift(entry);
      try { localStorage.setItem('trustify_history', JSON.stringify(history.slice(0, 12))); } catch(err){}
    
      if (type === 'image' && hasFile && hasFile.size < 1.5 * 1024 * 1024) {
        var reader = new FileReader();
        e.preventDefault();
        reader.onload = function(){
          history[0].preview = reader.result;
          try { localStorage.setItem('trustify_history', JSON.stringify(history.slice(0, 12))); } catch(err){}
          runOverlayThenSubmit(type, e.target);
        };
        reader.onerror = function(){ runOverlayThenSubmit(type, e.target); };
        reader.readAsDataURL(hasFile);
        return;
      }
    
      e.preventDefault();
      runOverlayThenSubmit(type, e.target);
    });
    
    function runOverlayThenSubmit(type, formEl){
      var overlay = document.getElementById('loadingOverlay');
      var status = document.getElementById('loadingText');
      var bar = document.getElementById('loadingBarFill');
      overlay.style.display = 'flex';
    
      var steps = { text: ['Scanning news database', 'Analyzing semantic logic', 'Validating NLI consensus', 'Generating verdict'],
                      image: ['Uploading forensic asset', 'Analyzing ELA (error level)', 'Detecting neural patterns', 'Generating verdict'],
                      video: ['Processing frame buffer', 'Analyzing temporal gaps', 'Checking audio-visual sync', 'Generating verdict'] }[type];
    
      steps.forEach(function(step, i){
        setTimeout(function(){
          status.textContent = step.toUpperCase().replace(/ /g, '_') + '...';
          bar.style.width = Math.round(((i + 1) / steps.length) * 100) + '%';
          if (i === steps.length - 1) setTimeout(function(){ formEl.submit(); }, 700);
        }, i * 900);
      });
    }
    
    renderHistory();
    applyRerun();