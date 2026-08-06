import gradio as gr
import torch
from diffusers import DiffusionPipeline

# Load an unrestricted, community fine-tuned SDXL model
model_id = "ChouiRRV/illustrious-xl10-improved-uncensored-v30-sdxl"
pipe = DiffusionPipeline.from_pretrained(
    model_id, 
    torch_dtype=torch.float16, 
    use_safetensors=True
).to("cuda")

# Disable safety checker
if hasattr(pipe, "safety_checker") and pipe.safety_checker is not None:
    pipe.safety_checker = None

def generate_image(prompt, negative_prompt):
    image = pipe(
        prompt=prompt, 
        negative_prompt=negative_prompt,
        width=1024, 
        height=1024,
        num_inference_steps=30
    ).images[0]
    return image

# Define the user interface layout
with gr.Blocks() as demo:
    gr.Markdown("# Uncensored SDXL Studio")
    with gr.Row():
        with gr.Column():
            prompt_input = gr.Textbox(label="Prompt", placeholder="Describe your image...")
            neg_input = gr.Textbox(label="Negative Prompt", placeholder="What to exclude...")
            submit_btn = gr.Button("Generate")
        with gr.Column():
            image_output = gr.Image(label="Generated Image")
            
    submit_btn.click(fn=generate_image, inputs=[prompt_input, neg_input], outputs=image_output)

demo.launch()



