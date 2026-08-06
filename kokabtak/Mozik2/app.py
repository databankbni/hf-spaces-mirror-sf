# tank_stars_hf.py
import gradio as gr

HTML_PAGE = """
<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Tank Stars - کنترل بازی</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            background: #111;
            overflow: hidden;
            height: 100vh;
            font-family: 'Segoe UI', Tahoma, sans-serif;
        }
        #game-frame {
            width: 100vw;
            height: 100vh;
            border: none;
            display: block;
        }
        #overlay {
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(10, 10, 30, 0.92);
            backdrop-filter: blur(12px);
            display: none;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            color: white;
            z-index: 9999;
            text-align: center;
            padding: 20px;
        }
        #overlay.show {
            display: flex;
            animation: fadeIn 0.6s ease-out;
        }
        #overlay h1 {
            font-size: 4rem;
            margin-bottom: 0.5rem;
            background: linear-gradient(135deg, #f7971e, #ffd200);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        #overlay p {
            font-size: 2rem;
            margin: 0.5rem 0;
            opacity: 0.9;
        }
        #overlay .sub {
            font-size: 1.2rem;
            opacity: 0.6;
            margin-top: 1rem;
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: scale(0.95); }
            to { opacity: 1; transform: scale(1); }
        }
        @media (max-width: 600px) {
            #overlay h1 { font-size: 2.5rem; }
            #overlay p { font-size: 1.5rem; }
        }
    </style>
</head>
<body>
    <iframe id="game-frame" src="https://www.crazygames.com/game/tank-stars-online" 
            allow="fullscreen" loading="lazy"></iframe>
    
    <div id="overlay">
        <h1>⏰ بازی بسه!</h1>
        <p>برو فردا بیا!</p>
        <div class="sub">۱۰ دقیقه بازی کردی، حالا استراحت کن 🧘</div>
    </div>

    <script>
        (function() {
            const TIMEOUT_MS = 10 * 60 * 1000;  // ۱۰ دقیقه
            const STORAGE_KEY = 'tank_stars_start_time';
            const overlay = document.getElementById('overlay');

            function showOverlay() {
                overlay.classList.add('show');
                localStorage.removeItem(STORAGE_KEY);
            }

            let startTime = localStorage.getItem(STORAGE_KEY);
            const now = Date.now();

            if (startTime) {
                const elapsed = now - parseInt(startTime, 10);
                if (elapsed >= TIMEOUT_MS) {
                    showOverlay();
                } else {
                    const remaining = TIMEOUT_MS - elapsed;
                    setTimeout(showOverlay, remaining);
                    // برای اطمینان، هر ۵ ثانیه یکبار هم چک می‌کنیم (در صورت تغییر زمان سیستم)
                    const interval = setInterval(() => {
                        if (Date.now() - parseInt(localStorage.getItem(STORAGE_KEY), 10) >= TIMEOUT_MS) {
                            clearInterval(interval);
                            showOverlay();
                        }
                    }, 5000);
                }
            } else {
                // شروع جدید
                localStorage.setItem(STORAGE_KEY, String(now));
                setTimeout(showOverlay, TIMEOUT_MS);
            }

            // در صورت رفرش شدن صفحه، اگر زمان تمام شده باشد، overlay نشان داده می‌شود
            window.addEventListener('load', function() {
                const stored = localStorage.getItem(STORAGE_KEY);
                if (stored && (Date.now() - parseInt(stored, 10) >= TIMEOUT_MS)) {
                    showOverlay();
                }
            });
        })();
    </script>
</body>
</html>
"""

def show_game():
    return gr.HTML(HTML_PAGE)

# ساخت رابط Gradio
with gr.Blocks(theme=gr.themes.Soft(), title="Tank Stars - کنترل زمان بازی") as demo:
    gr.Markdown("""
    # 🎮 **Tank Stars** – کنترل زمان بازی برای کودک
    بازی به صورت تمام‌صفحه نمایش داده می‌شود و پس از **۱۰ دقیقه** به‌طور خودکار قطع می‌گردد.
    """)
    show_game()

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)