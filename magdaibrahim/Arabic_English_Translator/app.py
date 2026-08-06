import gradio as gr
from transformers import MarianMTModel, MarianTokenizer

# تحميل الموديل والمفكك مباشرة لتفادي مشكلة الـ pipeline نهائياً
model_name = "Helsinki-NLP/opus-mt-ar-en"
tokenizer = MarianTokenizer.from_pretrained(model_name)
model = MarianMTModel.from_pretrained(model_name)

# دالة الترجمة المباشرة
def translate_text(text):
    if not text or not text.strip():
        return ""
    
    # تحويل النص إلى أرقام يفهمها الموديل
    inputs = tokenizer(text, return_tensors="pt", padding=True)
    
    # توليد نص الترجمة
    translated_tokens = model.generate(**inputs)
    
    # تحويل الأرقام الناتجة إلى نص إنجليزي مفهوم
    output_text = tokenizer.decode(translated_tokens[0], skip_special_tokens=True)
    return output_text

# بناء واجهة التطبيق باستخدام Gradio
demo = gr.Interface(
    fn=translate_text,
    inputs=gr.Textbox(lines=5, placeholder="اكتب النص العربي هنا...", label="النص العربي"),
    outputs=gr.Textbox(label="الترجمة بالإنجليزية"),
    title="مترجم من العربي إلى الإنجليزي",
    description="تطبيق مستقر للترجمة المباشرة باستخدام موديل Helsinki-NLP"
)

# تشغيل التطبيق
if __name__ == "__main__":
    demo.launch()