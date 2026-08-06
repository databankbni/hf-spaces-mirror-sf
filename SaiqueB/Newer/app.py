import gradio as gr
import os
from huggingface_hub import InferenceClient

# Automatically grabs the secret token you just added to the Space settings
hf_token = os.environ.get("HF_TOKEN")
client = InferenceClient("Qwen/Qwen2.5-7B-Instruct", token=hf_token)


# The blueprint for the framework
chapters = [
    "Section 1: Executive Summary & Core Concept",
    "Section 2: Operational Mechanics & Architecture",
    "Section 3: Macroeconomic & Microeconomic Impact",
    "Section 4: Risk Mitigation & Systemic Guardrails",
    "Section 5: Financial & Royalty Structuring",
    "Section 6: Regulatory Compliance & Governance"
]

def generate_single_section(industry, concept, current_index):
    """
    Generates a single section, wiping the previous text from the screen and memory.
    Updates the state index to know which chapter is next.
    """
    if not concept:
        yield "Please enter a Core Concept Summary.", current_index, gr.update()
        return

    # If all sections are done
    if current_index >= len(chapters):
        yield "All 6 sections are complete! Click Reset to start a new framework.", current_index, gr.update(visible=False)
        return

    chapter = chapters[current_index]
    
    # Overwrite the display text completely (wiping previous sections from the screen)
    display_text = f"## {chapter}\n\n"
    yield display_text, current_index, gr.update(interactive=False)
    
    # The prompt explicitly isolates the AI's memory to just this chapter
    prompt = (
        f"You are an expert technological and financial architect designing a framework for corporate auction. "
        f"Based strictly on this core concept summary: '{concept}', "
        f"write a comprehensive, highly detailed, and exhaustive text for '{chapter}'. "
        f"Do not reference previous chapters. Use precise institutional terminology, maintain a professional tone, and do not output any markdown headers, just the body text."
    )
    
    try:
        for message in client.chat_completion(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1000,
            stream=True,
        ):
            token = message.choices[0].delta.content
            if token:
                display_text += token
                yield display_text, current_index, gr.update(interactive=False)
    except Exception as e:
        display_text += f"\n\n*(Error generating section: {str(e)})*\n"
        # If it errors, we do not advance the index, letting you try that section again
        yield display_text, current_index, gr.update(interactive=True)
        return
        
    # Successfully finished this section. Advance to the next one.
    next_index = current_index + 1
    
    # Update the button text to show what the next click will do
    if next_index < len(chapters):
        btn_update = gr.update(value=f"Wipe Memory & Generate {chapters[next_index].split(':')[0]}", interactive=True)
    else:
        btn_update = gr.update(value="Framework Complete", interactive=False)
        
    yield display_text, next_index, btn_update

def reset_app():
    """Resets the state and UI to start a brand new framework."""
    return "", 0, gr.update(value="Generate Section 1", interactive=True, visible=True)

# Define the Gradio interface
with gr.Blocks(theme=gr.themes.Soft(), title="Saique Framework Generator") as demo:
    gr.Markdown("# Phase-by-Phase Framework Generator")
    gr.Markdown("This tool generates exhaustive chapters one at a time, wiping memory between generations to maximize detail and prevent AI fatigue.")
    
    # Hidden state to track which chapter we are currently on
    state_index = gr.State(0)
    
    with gr.Row():
        with gr.Column(scale=1):
            industry_input = gr.Textbox(
                label="Target Industry", 
                placeholder="e.g., Institutional Finance & Wealth Management"
            )
            concept_input = gr.Textbox(
                label="Core Concept Summary", 
                lines=15, 
                placeholder="Paste the core concept here..."
            )
            
            with gr.Row():
                generate_btn = gr.Button("Generate Section 1", variant="primary")
                reset_btn = gr.Button("Reset Framework", variant="secondary")
            
        with gr.Column(scale=2):
            output_display = gr.Markdown(label="Active Section")
            
    # Map the generation button
    generate_btn.click(
        fn=generate_single_section,
        inputs=[industry_input, concept_input, state_index],
        outputs=[output_display, state_index, generate_btn]
    )
    
    # Map the reset button
    reset_btn.click(
        fn=reset_app,
        inputs=[],
        outputs=[output_display, state_index, generate_btn]
    )

if __name__ == "__main__":
    demo.launch()