import os
from google import genai
import gradio as gr
from google.genai import types
client = genai.Client(api_key = os.getenv('GEMINI_API_KEY'))

languages = {
    "beginner": """you are give a Topic for explanation 
                explain like a 10-year-old limit the response to 500 words""",
    "intermediate":"""you are give a Topic for explanation 
                  explain it with technical details limit the response to 500 words""" ,
    "expert":"""you are give a Topic for explanation 
                explain in depth with examples, limit the response to 500 words""" 
}
def study_Assitant(question, language):
  system_prompt = languages[language]
  response = client.models.generate_content(
      model = "gemini-2.5-flash",
      config = types.GenerateContentConfig(
              system_instruction = system_prompt,
              temperature = 0.5
      ),
      contents = question
  )
  return response.text

demo = gr.Interface(
    fn = study_Assitant,
    inputs = [
        gr.Textbox(lines = 4, placeholder = "Ask any question", label = "Question"),
        gr.Radio(label = "Language", choices = list(languages.keys()), value = "beginner")
    ],
    outputs = "text",
    title = "Study Assistant",
    description = "Ask me anything"
)

demo.launch(debug = True)
