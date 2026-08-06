import os
import asyncio
import gradio as gr
from cli import platform_converter
from models import MarketingCopy, TransformedMessage
from realtime_pipeline import run_realtime_pipeline, run_transformer_pipeline

# Platform specific styling colors for UI rendering
PLATFORM_STYLES = {
    "instagram": {"bg": "#E1306C", "text": "white", "icon": "📸"},
    "linkedin": {"bg": "#0077B5", "text": "white", "icon": "💼"},
    "email": {"bg": "#333333", "text": "white", "icon": "✉️"},
    "twitter": {"bg": "#1DA1F2", "text": "white", "icon": "🐦"},
    "x": {"bg": "#000000", "text": "white", "icon": "❌"}
}

def format_html_card(copy: MarketingCopy, cta_link: str = None) -> str:
    """
    Formats the validated copy output into a beautiful HTML card with premium CSS styling.
    Embeds the CTA as a real clickable button that opens the user's custom link.
    """
    platform_name = copy.platform.lower()
    style = PLATFORM_STYLES.get(platform_name, {"bg": "#555555", "text": "white", "icon": "📝"})
    
    # Fallback to standard URL if none is provided
    link = cta_link.strip() if cta_link and cta_link.strip() else "https://huggingface.co/spaces"
    
    hashtags_html = ""
    if copy.hashtags:
        tags = [f"<span style='color: {style['bg']}; font-weight: bold;'>#{tag}</span>" for tag in copy.hashtags]
        hashtags_html = f"<div style='margin-top: 10px;'>{' '.join(tags)}</div>"
        
    card = f"""
    <div style="
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        padding: 20px;
        margin-bottom: 20px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        background-color: white;
    ">
        <div style="
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid #f0f0f0;
            padding-bottom: 12px;
            margin-bottom: 16px;
        ">
            <span style="
                background-color: {style['bg']};
                color: {style['text']};
                padding: 6px 12px;
                border-radius: 20px;
                font-weight: bold;
                font-size: 0.85em;
                display: inline-flex;
                align-items: center;
                gap: 6px;
            ">
                <span>{style['icon']}</span> {copy.platform.upper()}
            </span>
            <span style="color: #666; font-size: 0.85em; font-weight: 500;">
                📏 {copy.character_count} chars
            </span>
        </div>
        
        <h4 style="margin: 0 0 12px 0; color: #111; font-size: 1.15em; font-weight: 700; line-height: 1.3;">
            Subject/Headline: <span style="font-weight: 500; color: #333;">{copy.headline}</span>
        </h4>
        
        <div style="
            background-color: #f9f9f9;
            border-left: 4px solid {style['bg']};
            padding: 12px 16px;
            border-radius: 4px;
            font-size: 1em;
            color: #2c3e50;
            line-height: 1.6;
            white-space: pre-wrap;
            margin-bottom: 16px;
        ">{copy.body_content}</div>
        
        {hashtags_html}
        
        <div style="
            margin-top: 16px;
            padding-top: 12px;
            border-top: 1px dashed #e0e0e0;
            display: flex;
            flex-direction: column;
            align-items: flex-start;
            gap: 8px;
        ">
            <strong style="color: #555; font-size: 0.9em;">Clickable CTA Button:</strong>
            <a href="{link}" target="_blank" style="
                color: white;
                font-weight: 600;
                background-color: {style['bg']};
                padding: 8px 16px;
                border-radius: 6px;
                font-size: 0.9em;
                text-decoration: none;
                display: inline-block;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                transition: transform 0.1s ease;
            " onmouseover="this.style.opacity='0.9'" onmouseout="this.style.opacity='1.0'">
                {copy.call_to_action} ➔
            </a>
        </div>
    </div>
    """
    return card

def format_transformer_card(copy: TransformedMessage) -> str:
    """
    Formats the tone-transformed message output into a beautiful HTML card.
    """
    card = f"""
    <div style="
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        padding: 20px;
        margin-bottom: 20px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        background-color: white;
    ">
        <div style="
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid #f0f0f0;
            padding-bottom: 12px;
            margin-bottom: 16px;
        ">
            <span style="
                background-color: #6B46C1;
                color: white;
                padding: 6px 12px;
                border-radius: 20px;
                font-weight: bold;
                font-size: 0.85em;
                display: inline-flex;
                align-items: center;
                gap: 6px;
            ">
                <span>🔄</span> REWRITTEN TONE: {copy.target_tone.upper()}
            </span>
        </div>
        
        <div style="font-size: 0.85em; color: #718096; margin-bottom: 6px; font-weight: 500;">Original Message:</div>
        <div style="
            background-color: #f7fafc;
            border-left: 3px solid #cbd5e0;
            padding: 8px 12px;
            border-radius: 4px;
            font-size: 0.9em;
            color: #4a5568;
            margin-bottom: 16px;
            white-space: pre-wrap;
        ">{copy.original_message}</div>
        
        <div style="font-size: 0.95em; color: #2D3748; font-weight: 700; margin-bottom: 6px;">Transformed Output:</div>
        <div style="
            background-color: #ebf8ff;
            border-left: 4px solid #3182ce;
            padding: 12px 16px;
            border-radius: 4px;
            font-size: 1em;
            color: #2b6cb0;
            line-height: 1.6;
            white-space: pre-wrap;
            margin-bottom: 16px;
        ">{copy.transformed_message}</div>
        
        <div style="
            margin-top: 16px;
            padding-top: 12px;
            border-top: 1px dashed #e0e0e0;
            font-size: 0.85em;
            color: #718096;
            line-height: 1.4;
        ">
            <strong>Transformation adjustment notes:</strong> {copy.explanation}
        </div>
    </div>
    """
    return card

def trigger_generation(product: str, tone: str, selected_platforms: list[str], temp: float, top_p: float, force_mock: bool, cta_link: str) -> str:
    """
    Wrapper for Gradio UI interface to run the async copywriting pipeline.
    """
    if not product.strip():
        return "<p style='color: red; font-weight: bold;'>Error: Please enter a product description.</p>"
    if not selected_platforms:
        return "<p style='color: red; font-weight: bold;'>Error: Please select at least one platform.</p>"
        
    resolved_platforms = []
    for plat in selected_platforms:
        try:
            resolved_platforms.append(platform_converter(plat))
        except Exception as e:
            return f"<p style='color: red; font-weight: bold;'>Error parsing platform '{plat}': {e}</p>"
            
    requests = [(product, plat, tone) for plat in resolved_platforms]
    
    results = asyncio.run(run_realtime_pipeline(
        requests=requests,
        model="gpt-4o-mini",
        temp=temp,
        top_p=top_p,
        concurrency_limit=10,
        force_mock=force_mock
    ))
    
    html_out = ""
    for res in results:
        if isinstance(res, Exception):
            html_out += f"""
            <div style="border: 1px solid #f5c2c2; background-color: #fcf2f2; color: #a94442; padding: 15px; border-radius: 8px; margin-bottom: 20px;">
                <strong>Error generating copywriting output:</strong> {str(res)}
            </div>
            """
        elif isinstance(res, MarketingCopy):
            html_out += format_html_card(res, cta_link)
            
    return html_out

def trigger_message_transformation(message: str, selected_tones: list[str], temp: float, top_p: float, force_mock: bool) -> str:
    """
    Wrapper for Gradio UI to run message tone transformations.
    """
    if not message.strip():
        return "<p style='color: red; font-weight: bold;'>Error: Please enter a message to transform.</p>"
    if not selected_tones:
        return "<p style='color: red; font-weight: bold;'>Error: Please select at least one target tone.</p>"
        
    results = asyncio.run(run_transformer_pipeline(
        message=message,
        tones=selected_tones,
        model="gpt-4o-mini",
        temp=temp,
        top_p=top_p,
        concurrency_limit=10,
        force_mock=force_mock
    ))
    
    html_out = ""
    for res in results:
        if isinstance(res, Exception):
            html_out += f"""
            <div style="border: 1px solid #f5c2c2; background-color: #fcf2f2; color: #a94442; padding: 15px; border-radius: 8px; margin-bottom: 20px;">
                <strong>Error transforming message tone:</strong> {str(res)}
            </div>
            """
        elif isinstance(res, TransformedMessage):
            html_out += format_transformer_card(res)
            
    return html_out

# Build beautiful Gradio Interface with custom theme
theme = gr.themes.Soft(
    primary_hue="indigo",
    secondary_hue="pink",
    neutral_hue="slate",
).set(
    button_primary_background_fill="*primary_500",
    button_primary_background_fill_hover="*primary_600",
    block_title_text_weight="700",
)

with gr.Blocks(title="Copywriting & Tone Transformer Engine") as demo:
    gr.HTML("""
    <div style="text-align: center; margin-bottom: 20px;">
        <h1 style="color: #2D3748; font-size: 2.2em; font-weight: 800; margin-bottom: 5px;">✍️ Automated Copywriting & Tone Transformer</h1>
        <p style="color: #718096; font-size: 1.1em; max-width: 650px; margin: 0 auto;">
            Enterprise-grade Generative AI Copywriter. Generate safe, high-converting social copy, or rewrite messages into any target tone.
        </p>
    </div>
    """)
    
    # Global settings shared across modes
    with gr.Row():
        with gr.Column():
            simulation_input = gr.Checkbox(
                label="Run in Simulation Mode (Offline / Free Test)",
                value=not (bool(os.environ.get("OPENAI_API_KEY")) or bool(os.environ.get("GEMINI_API_KEY"))),
                info="Forces offline mock generation to avoid spending API credits or hitting billing quota errors."
            )
            
    with gr.Tabs():
        # Mode 1: Social Copywriting
        with gr.Tab("📢 Social Copywriting Generator"):
            gr.HTML("<p style='color: #4a5568; margin-bottom: 15px;'>Enter your product facts and describe its features to generate high-converting promotional copies for social media and emails.</p>")
            with gr.Row():
                with gr.Column(scale=4):
                    with gr.Group():
                        product_input = gr.Textbox(
                            label="Product Name / Facts / Description", 
                            placeholder="Enter key details about your product (e.g. Smart Water Bottle)...", 
                            lines=5,
                            max_lines=10
                        )
                        cta_link_input = gr.Textbox(
                            label="CTA Button Redirect Link (Optional)", 
                            placeholder="e.g. https://yourresumebuilder.com or https://mysite.com",
                            value="https://huggingface.co/spaces",
                            info="The generated CTA cards will turn into clickable buttons that redirect visitors to this link."
                        )
                        tone_input = gr.Dropdown(
                            choices=["witty", "professional", "bold", "educational", "empathetic", "creative"],
                            value="witty",
                            label="Target Tone of Voice",
                            allow_custom_value=True
                        )
                        platforms_input = gr.CheckboxGroup(
                            choices=["instagram", "linkedin", "email", "twitter"],
                            value=["instagram", "twitter"],
                            label="Target Platforms"
                        )
                        
                    with gr.Accordion("Advanced Parameters", open=False):
                        temp_input = gr.Slider(minimum=0.1, maximum=1.5, value=0.7, step=0.1, label="Temperature (Creativity)")
                        top_p_input = gr.Slider(minimum=0.1, maximum=1.0, value=0.9, step=0.05, label="Top-P")
                        
                    generate_btn = gr.Button("Generate Marketing Copy", variant="primary", size="lg")
                    
                with gr.Column(scale=5):
                    gr.HTML("<h3 style='margin-top: 0; color: #2D3748; font-weight: 700;'>✨ Copywriting Generation Feed</h3>")
                    output_display = gr.HTML(
                        value="<p style='color: #718096; font-style: italic;'>Your generated copywriting outputs will appear here...</p>"
                    )
            
            # Setup Copywriting Examples
            gr.Examples(
                examples=[
                    ["Smart Coffee Mug that keeps your drinks hot all day via Bluetooth app controls", "https://huggingface.co/spaces", "witty", ["instagram", "twitter"], 0.8, 0.95, True],
                    ["AI Resume Builder that creates ATS-friendly resumes in minutes", "https://huggingface.co/spaces", "professional", ["email", "linkedin"], 0.5, 0.85, True]
                ],
                inputs=[product_input, cta_link_input, tone_input, platforms_input, temp_input, top_p_input, simulation_input]
            )
            
        # Mode 2: Message Tone Transformer
        with gr.Tab("🔄 Message Tone Transformer"):
            gr.HTML("<p style='color: #4a5568; margin-bottom: 15px;'>Enter any personal or business message (e.g. 'I can't attend the meeting today') and rewrite it to match different communicative tones.</p>")
            with gr.Row():
                with gr.Column(scale=4):
                    with gr.Group():
                        message_input = gr.Textbox(
                            label="Original Message", 
                            placeholder="Enter the message you want to rewrite (e.g. I can't attend today's meeting)...", 
                            lines=5,
                            max_lines=10
                        )
                        tones_input = gr.CheckboxGroup(
                            choices=["professional", "friendly", "casual", "witty", "bold", "creative"],
                            value=["professional", "friendly"],
                            label="Target Tones to Generate"
                        )
                        
                    with gr.Accordion("Advanced Parameters", open=False):
                        trans_temp_input = gr.Slider(minimum=0.1, maximum=1.5, value=0.7, step=0.1, label="Temperature (Creativity)")
                        trans_top_p_input = gr.Slider(minimum=0.1, maximum=1.0, value=0.9, step=0.05, label="Top-P")
                        
                    transform_btn = gr.Button("Transform Message Tone", variant="primary", size="lg")
                    
                with gr.Column(scale=5):
                    gr.HTML("<h3 style='margin-top: 0; color: #2D3748; font-weight: 700;'>✨ Transformed Message Feed</h3>")
                    trans_output_display = gr.HTML(
                        value="<p style='color: #718096; font-style: italic;'>Your rewritten messages will appear here...</p>"
                    )
            
            # Setup Transformer Examples
            gr.Examples(
                examples=[
                    ["I cannot attend today's meeting.", ["professional", "friendly", "casual"], 0.7, 0.9, True],
                    ["I finished the report and I think it is pretty good.", ["professional", "witty", "bold"], 0.7, 0.9, True]
                ],
                inputs=[message_input, tones_input, trans_temp_input, trans_top_p_input, simulation_input]
            )

        # Mode 3: Copywriting Resource Hub (New addition based on user request)
        with gr.Tab("📚 Useful Copywriting & Platform Resources"):
            gr.HTML("""
            <div style="padding: 20px; font-family: sans-serif; color: #2D3748;">
                <h3 style="margin-top: 0; color: #4F46E5; font-size: 1.5em; border-bottom: 2px solid #E2E8F0; padding-bottom: 8px;">📚 Marketing & Platform Strategy Hub</h3>
                <p style="color: #4A5568; font-size: 1.05em; line-height: 1.5;">
                    Optimize your outreach and posting strategy with these curated, platform-specific growth checklists.
                </p>
                
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-top: 20px;">
                    
                    <!-- LinkedIn Card -->
                    <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 16px; background-color: #F8FAFC;">
                        <h4 style="margin: 0 0 10px 0; color: #0077B5; font-size: 1.2em;">💼 LinkedIn Professional Outreach</h4>
                        <ul style="padding-left: 20px; margin: 0; line-height: 1.6; color: #4A5568;">
                            <li><strong>Best Posting Times</strong>: Tuesdays and Thursdays between 9:00 AM - 12:00 PM.</li>
                            <li><strong>Hook Formula</strong>: Open with a bold question or a shocking data point in the first 2 lines (before the 'see more' button).</li>
                            <li><strong>Engagement Secret</strong>: Put your CTA link in the <em>first comment</em> rather than the post body to preserve organic reach.</li>
                        </ul>
                    </div>

                    <!-- Instagram Card -->
                    <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 16px; background-color: #F8FAFC;">
                        <h4 style="margin: 0 0 10px 0; color: #E1306C; font-size: 1.2em;">📸 Instagram Engagement Guidelines</h4>
                        <ul style="padding-left: 20px; margin: 0; line-height: 1.6; color: #4A5568;">
                            <li><strong>Bio Link</strong>: Always instruct readers to click the link in your bio (e.g., "Link in Bio" CTA).</li>
                            <li><strong>Hashtag Limit</strong>: Hugging Face space restricts Twitter to 2, but Instagram performs best with 5-11 relevant, niche hashtags.</li>
                            <li><strong>Visual Anchor</strong>: Place your primary CTA in bold text directly on the image/reel, not just in the caption.</li>
                        </ul>
                    </div>

                    <!-- Email Card -->
                    <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 16px; background-color: #F8FAFC;">
                        <h4 style="margin: 0 0 10px 0; color: #333; font-size: 1.2em;">✉️ Email Marketing Best Practices</h4>
                        <ul style="padding-left: 20px; margin: 0; line-height: 1.6; color: #4A5568;">
                            <li><strong>Subject Line Limit</strong>: Keep it under 50 characters so it doesn't get cut off on mobile devices.</li>
                            <li><strong>First Name Personalization</strong>: Include variables in headers (e.g. "Hi [Name]") to boost open rates by 22%.</li>
                            <li><strong>Single CTA Rule</strong>: Have only <em>one</em> clear primary action (like the button below your email cards).</li>
                        </ul>
                    </div>

                    <!-- Twitter / X Card -->
                    <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 16px; background-color: #F8FAFC;">
                        <h4 style="margin: 0 0 10px 0; color: #1DA1F2; font-size: 1.2em;">🐦 Twitter / X Growth Playbook</h4>
                        <ul style="padding-left: 20px; margin: 0; line-height: 1.6; color: #4A5568;">
                            <li><strong>Character Limit</strong>: Constrained strictly to 280 characters. Every word and emoji must provide value.</li>
                            <li><strong>Thread Hook</strong>: Use a clear "Before vs After" or "How to" framework to encourage users to click the thread.</li>
                            <li><strong>CTA Placement</strong>: Never put your link in the first tweet. Put the link in the <em>reply</em> of your thread.</li>
                        </ul>
                    </div>
                    
                </div>
            </div>
            """)

    # Wire up button event handlers
    generate_btn.click(
        fn=trigger_generation,
        inputs=[product_input, tone_input, platforms_input, temp_input, top_p_input, simulation_input, cta_link_input],
        outputs=output_display
    )
    
    transform_btn.click(
        fn=trigger_message_transformation,
        inputs=[message_input, tones_input, trans_temp_input, trans_top_p_input, simulation_input],
        outputs=trans_output_display
    )

if __name__ == "__main__":
    if not (os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        print("[WARNING] No API key (OpenAI/Gemini) detected. Running Web interface in local simulation mode.")
    demo.launch(theme=theme)
