import gradio as gr

def waseem_chatbot(message, history):
    msg = message.strip().lower()
    
    # الإجابة التلقائية للأسئلة الشائعة والمعلومات العامة
    if "محافظات" in msg and "اليمن" in msg:
        response = "تتكون الجمهورية اليمنية إدارياً من 22 محافظة (شملت عدن، صنعاء، تعز، الحديدة، وغيرها)."
    elif "عاصمه" in msg or "عاصمة" in msg:
        if "اليمن" in msg:
            response = "عاصمة اليمن السياسية هي صنعاء، بينما العاصمة الاقتصادية والسيادية هي عدن."
        else:
            response = "يرجى تحديد الدولة لمعرفة عاصمتها بدقة."
    elif "عدن" in msg:
        response = "عدن هي العاصمة المؤقتة لليمن، وتضم ميناءً استراتيجياً ومنطقة حرة ومشاريع تقنية واعدة."
    elif "مرحبا" in msg or "السلام" in msg:
        response = "أهلاً بك يا مهندس وسيم. أنا مساعدك الذكي، اطرح أي سؤال وسأقوم بالإجابة عليه تلقائياً!"
    elif "python" in msg or "بايثون" in msg:
        response = "بايثون هي لغة البرمجة المستخدمة لتطوير هذه المنظومة بالكامل مع مكتبات Gradio و YOLO."
    else:
        # رد تلقائي ذكي وشامل لأي سؤال آخر يتم طرحه
        response = f"سؤال ممتاز يا وسيم حول ('{message}'). بما أنني أعمل محلياً، يمكنك إضافة أي قاعدة بيانات أو ربطي بنموذج لغوي مفتوح المصدر لتحليله بدقة فورية."

    return response

# بناء الواجهة
demo = gr.ChatInterface(
    fn=waseem_chatbot,
    title="🤖 الوسيم شات بوت الذكي والتلقائي",
    description="مساعدك الذكي للإجابة على الأسئلة العامة والبرمجية تلقائياً.",
    chatbot=gr.Chatbot(height=500),
    textbox=gr.Textbox(placeholder="اسأل الوسيم أي سؤال... (مثال: كم محافظات اليمن)", container=False, scale=7),
    submit_btn="إرسال 🚀",
)

if __name__ == "__main__":
    demo.launch()
