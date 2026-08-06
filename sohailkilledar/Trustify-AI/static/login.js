function applyThemeIcon(theme){
    var icon = document.getElementById('themeIcon');
    if (icon) icon.className = theme !== 'light' ? 'fas fa-moon' : 'fas fa-sun';
  }
  function toggleTheme(){
    var html = document.documentElement;
    var next = (html.getAttribute('data-theme') || 'dark') === 'dark' ? 'light' : 'dark';
    html.setAttribute('data-theme', next);
    try { localStorage.setItem('trustify_theme', next); } catch(e){}
    applyThemeIcon(next);
  }
  applyThemeIcon(document.documentElement.getAttribute('data-theme') || 'dark');
  
  var mode = 'signin';
  function switchTab(next){
    mode = next;
    document.getElementById('tabSignIn').classList.toggle('active', next === 'signin');
    document.getElementById('tabSignUp').classList.toggle('active', next === 'signup');
    document.getElementById('fieldName').style.display = next === 'signup' ? 'block' : 'none';
    document.getElementById('submitBtn').textContent = next === 'signup' ? 'Create Account' : 'Sign In';
    document.getElementById('formError').style.display = 'none';
  }
  
  function nextUrl(){
    var params = new URLSearchParams(window.location.search);
    return params.get('next') || 'index.html';
  }
  
  document.getElementById('authForm').addEventListener('submit', function(e){
    e.preventDefault();
    var email = document.getElementById('email').value.trim();
    var password = document.getElementById('password').value;
    var name = document.getElementById('name').value.trim();
    var errorEl = document.getElementById('formError');
  
    if (!email || !password) {
      errorEl.textContent = 'Enter an email and password to continue.';
      errorEl.style.display = 'block';
      return;
    }
    errorEl.style.display = 'none';
  
    var session = { type: 'user', email: email, name: name || email.split('@')[0] };
    try { localStorage.setItem('trustify_session', JSON.stringify(session)); } catch(err){}
    window.location.href = nextUrl();
  });
  
  function continueAsGuest(){
    try { localStorage.setItem('trustify_session', JSON.stringify({ type: 'guest' })); } catch(e){}
    window.location.href = nextUrl();
  }

  // --- Google Sign-In Integration ---
  
  function parseJwt(token) {
    var base64Url = token.split('.')[1];
    var base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
    var jsonPayload = decodeURIComponent(window.atob(base64).split('').map(function(c) {
        return '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2);
    }).join(''));
    return JSON.parse(jsonPayload);
  }

  function handleGoogleCredentialResponse(response) {
    try {
      var responsePayload = parseJwt(response.credential);
      
      var session = {
        type: 'google',
        email: responsePayload.email,
        name: responsePayload.name,
        picture: responsePayload.picture
      };

      localStorage.setItem('trustify_session', JSON.stringify(session));
      window.location.href = nextUrl();
    } catch (err) {
      var errorEl = document.getElementById('formError');
      if (errorEl) {
        errorEl.textContent = 'Google sign-in failed. Please try again.';
        errorEl.style.display = 'block';
      }
    }
  }

  // --- Render Google button at a real pixel width (GSI does not support
  //     the '100%' the HTML-attribute config used, which made it shrink
  //     to Google's default fixed size). Match it to the guest button's
  //     actual rendered width so both sit flush with each other. ---
  function renderGoogleButton(){
    var target = document.getElementById('googleSignInBtn');
    var guestBtn = document.querySelector('.guest-btn');
    if (!target || !guestBtn || typeof google === 'undefined' || !google.accounts) return;
    target.innerHTML = '';
    var matchWidth = Math.round(guestBtn.getBoundingClientRect().width);
    google.accounts.id.renderButton(target, {
      type: 'standard',
      shape: 'rectangular',
      theme: 'outline',
      text: 'signin_with',
      size: 'large',
      width: Math.min(Math.max(matchWidth, 200), 400)
    });
  }

  window.addEventListener('load', function(){
    setTimeout(renderGoogleButton, 50);
  });
  window.addEventListener('resize', function(){
    clearTimeout(window.__gsiResizeTimer);
    window.__gsiResizeTimer = setTimeout(renderGoogleButton, 150);
  });
