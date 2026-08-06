import os
import sys
import subprocess
import re
import asyncio
import torch

# --- ⚠️ ম্যাজিক হ্যাক ৩ (PyTorch Security Bypass) ---
_original_load = torch.load
def _patched_load(*args, **kwargs):
    kwargs['weights_only'] = False
    return _original_load(*args, **kwargs)
torch.load = _patched_load

# --- ⚠️ ব্যাকডোর হ্যাক (Runtime Installation) ---
print("Checking RVC dependencies...")
try:
    from rvc_python.infer import RVCInference
    rvc_available = True
except ImportError:
    print("RVC not found. Using Backdoor Hack to install it silently... Please wait 1-2 minutes.")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pip==23.3.2"])
    subprocess.check_call([sys.executable, "-m", "pip", "install", "rvc-python==0.1.5", "faiss-cpu"])
    try:
        from rvc_python.infer import RVCInference
        rvc_available = True
        print("RVC Module Installed and Loaded Successfully!")
    except Exception as e:
        rvc_available = False
        print(f"RVC Backdoor Hack failed: {e}")

import gradio as gr
import soundfile as sf
import ChatTTS
import edge_tts
from pydub import AudioSegment

# --- ⚠️ ম্যাজিক হ্যাক ২ (ChatTTS Monkey Patch) ---
import transformers.pytorch_utils as pt_utils
if not hasattr(pt_utils, 'isin_mps_friendly'):
    pt_utils.isin_mps_friendly = torch.isin

# --- ১. মডেল লোডিং সেকশন ---
print("ChatTTS Model Loading...")
chat = ChatTTS.Chat()
chat.load(compile=False) 
print("ChatTTS Loaded Successfully!")

if rvc_available:
    try:
        rvc_model = RVCInference(device="cpu")
        rvc_model.load_model("indian_220e_2420s.pth")
        print("XTTS/RVC Custom Model Loaded Successfully!")
    except Exception as e:
        print(f"Error loading RVC model: {e}")

# --- ২. ফাংশন সেকশন ---

# (ক) স্টুডিও কোয়ালিটি ফিল্টার 
def apply_studio_eq(audio_path):
    try:
        audio = AudioSegment.from_file(audio_path)
        audio = audio.normalize() 
        output_path = "studio_enhanced_" + os.path.basename(audio_path)
        audio.export(output_path, format="mp3")
        return output_path
    except:
        return audio_path

# (খ) মাল্টি-ক্যারেক্টার স্টোরি মেকার
async def generate_story_audio(script):
    if not script.strip(): return None
    
    voice_map = {
        "[narrator]": {"voice": "bn-BD-NabanitaNeural", "rate": "-10%", "pitch": "+0Hz"},
        "[male]": {"voice": "bn-BD-PradeepNeural", "rate": "+0%", "pitch": "-5Hz"},
        "[female]": {"voice": "bn-IN-TanishaaNeural", "rate": "+5%", "pitch": "+5Hz"},
        "[old]": {"voice": "bn-IN-BashkarNeural", "rate": "-15%", "pitch": "-10Hz"}
    }
    
    segments = re.split(r'(\[(?:Narrator|Male|Female|Old)\])', script, flags=re.IGNORECASE)
    final_audio = AudioSegment.empty()
    current_tag = "[narrator]"
    
    for i, segment in enumerate(segments):
        segment = segment.strip()
        if not segment: continue
        
        if segment.lower() in voice_map.keys():
            current_tag = segment.lower()
            continue
            
        text = segment
        config = voice_map[current_tag]
        temp_file = f"temp_{i}.mp3"
        
        try:
            communicate = edge_tts.Communicate(text=text, voice=config["voice"], rate=config["rate"], pitch=config["pitch"])
            await communicate.save(temp_file)
            audio_part = AudioSegment.from_mp3(temp_file)
            final_audio += audio_part
            os.remove(temp_file)
        except Exception as e:
            print(f"Error on segment {i}: {e}")
        
    output_file = "story_output.mp3"
    final_audio.export(output_file, format="mp3")
    return apply_studio_eq(output_file)

# (গ) বাংলা Edge-TTS (সিঙ্গেল ভয়েস)
async def generate_bengali_advanced(text, voice_type, rate, pitch, use_studio_eq):
    if not text.strip(): return None
    voice = "bn-IN-TanishaaNeural"
    if voice_type == "বাংলাদেশি মেয়ে (Nabanita)": voice = "bn-BD-NabanitaNeural"
    elif voice_type == "বাংলাদেশি ছেলে (Pradeep)": voice = "bn-BD-PradeepNeural"
    elif voice_type == "ইন্ডিয়ান ছেলে (Bashkar)": voice = "bn-IN-BashkarNeural"
        
    try:
        output_file = "bengali_output.mp3"
        rate_str = f"+{rate}%" if rate >= 0 else f"{rate}%"
        pitch_str = f"+{pitch}Hz" if pitch >= 0 else f"{pitch}Hz"
        
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate_str, pitch=pitch_str)
        await communicate.save(output_file)
        
        if use_studio_eq:
            output_file = apply_studio_eq(output_file)
            
        return output_file
    except Exception as e:
        print(f"Bengali TTS Error: {e}")
        return None

# (ঘ) RVC স্পিচ-টু-স্পিচ (ভয়েস ক্লোনিং)
def generate_rvc_voice(audio_input, pitch_shift):
    if not rvc_available: return "RVC is disabled due to package conflicts."
    if audio_input is None: return None
    try:
        output_file = "rvc_output.wav"
        rvc_model.set_params(f0up_key=pitch_shift, f0method="rmvpe", index_rate=0.75)
        rvc_model.infer_file(audio_input, output_file)
        return output_file
    except Exception as e:
        print(f"RVC Error: {e}")
        return None

# (ঙ) ChatTTS (ইংরেজি)
def generate_chattts(text, speed, voice_seed):
    if not text.strip(): return None
    speed_tag = "[speed_5]"
    if speed == "Very Slow": speed_tag = "[speed_1]" 
    elif speed == "Slow": speed_tag = "[speed_3]"
    elif speed == "Fast": speed_tag = "[speed_8]"
        
    try:
        torch.manual_seed(voice_seed)
        rand_spk = chat.sample_random_speaker()
        params_infer_code = ChatTTS.Chat.InferCodeParams(prompt=speed_tag, spk_emb=rand_spk)
        wavs = chat.infer([text], params_infer_code=params_infer_code)
        output_file = "chattts_output.wav"
        sf.write(output_file, wavs[0], 24000)
        return output_file
    except:
        return None

# --- ৩. ইউজার ইন্টারফেস (UI) ডিজাইন ---
with gr.Blocks(theme=gr.themes.Soft()) as app:
    gr.Markdown("## 🎙️ ওপু চৌধুরী'র আল্টিমেট এআই ভয়েস স্টুডিও")
    
    with gr.Tabs():
        # ট্যাব ১
        with gr.TabItem("🎭 ভয়েস ক্লোনিং (RVC - ১০০% ইমোশন)"):
            gr.Markdown("**💡 ডিরেক্টর গাইড:** এখানে আপনি নিজের গলায় স্ক্রিপ্টটি ইমোশন দিয়ে রেকর্ড করে আপলোড করবেন। আপনার নিজের শ্বাস, কান্না বা হাসির স্টাইল ঠিক রেখে এটি আপনার আপলোড করা **indian_220e** মডেলের গলায় কনভার্ট হয়ে যাবে। *(নোট: ছেলে গলা থেকে মেয়ে গলায় কনভার্ট করতে Pitch Shift +12 দিন।)*")
            with gr.Column():
                rvc_audio = gr.Audio(label="আপনার রেকর্ড করা অডিও আপলোড করুন", type="filepath")
                rvc_pitch = gr.Slider(minimum=-12, maximum=12, step=1, value=0, label="Pitch Shift (ছেলে থেকে মেয়ে হলে +12)")
                rvc_btn = gr.Button("ভয়েস কনভার্ট করুন", variant="primary")
                rvc_out = gr.Audio(label="ফাইনাল RVC আউটপুট", type="filepath")
            rvc_btn.click(fn=generate_rvc_voice, inputs=[rvc_audio, rvc_pitch], outputs=rvc_out)

        # ট্যাব ২
        with gr.TabItem("🎬 বাংলা স্টোরি ডিরেক্টর (Multi-Character)"):
            gr.Markdown("**গাইড:** ডায়ালগের আগে ক্যারেক্টার ট্যাগ ব্যবহার করুন: `[Narrator]`, `[Male]`, `[Female]`, `[Old]`. সাসপেন্সের জন্য তিনটি ডট `...` দিন।")
            story_text = gr.Textbox(label="আপনার স্টোরি স্ক্রিপ্ট", lines=8, placeholder="[Narrator] এক গ্রামে...\n[Old] আমার খুব কষ্ট হচ্ছে...")
            story_btn = gr.Button("গল্পের অডিও তৈরি করুন", variant="primary")
            story_out = gr.Audio(label="ফাইনাল স্টোরি (Studio EQ Enhanced)", type="filepath")
            story_btn.click(fn=generate_story_audio, inputs=story_text, outputs=story_out)

        # ট্যাব ৩
        with gr.TabItem("🎙️ উন্নত বাংলা TTS (Single Voice)"):
            bn_text = gr.Textbox(label="বাংলা স্ক্রিপ্ট লিখুন", lines=4)
            bn_voice = gr.Dropdown(["বাংলাদেশি মেয়ে (Nabanita)", "বাংলাদেশি ছেলে (Pradeep)", "ইন্ডিয়ান মেয়ে (Tanishaa)", "ইন্ডিয়ান ছেলে (Bashkar)"], value="বাংলাদেশি মেয়ে (Nabanita)", label="ভয়েস")
            with gr.Row():
                bn_rate = gr.Slider(-50, 50, step=1, value=-10, label="কথার গতি (Speed %)")
                bn_pitch = gr.Slider(-50, 50, step=1, value=0, label="গলার স্বর (Pitch Hz)")
            bn_eq = gr.Checkbox(label="🎧 Studio EQ (ন্যাচারাল সাউন্ড)", value=True)
            bn_btn = gr.Button("অডিও জেনারেট করুন", variant="primary")
            bn_out = gr.Audio(label="আউটপুট", type="filepath")
            bn_btn.click(fn=generate_bengali_advanced, inputs=[bn_text, bn_voice, bn_rate, bn_pitch, bn_eq], outputs=bn_out)

        # ট্যাব ৪
        with gr.TabItem("🇬🇧 ইংরেজি (ChatTTS)"):
            chat_text = gr.Textbox(label="English Script", lines=4, placeholder="Hello... [laugh]")
            with gr.Row():
                chat_speed = gr.Dropdown(["Very Slow", "Slow", "Normal", "Fast"], value="Slow", label="Speed")
                chat_seed = gr.Slider(1, 10000, step=1, value=42, label="Voice Seed")
            chat_btn = gr.Button("Generate", variant="primary")
            chat_out = gr.Audio(label="Output", type="filepath")
            chat_btn.click(fn=generate_chattts, inputs=[chat_text, chat_speed, chat_seed], outputs=chat_out)

if __name__ == "__main__":
    app.launch(ssr_mode=False)
