import gradio as gr
import google.generativeai as genai
import os
import json
from PIL import Image # Required for handling image files
# Load the API key from HF Space secrets and configure Gemini once at startup
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

# --- Configuration and Helper Functions ---

# Define the JSON schema as a separate string
JSON_SCHEMA_EXAMPLE = """
{
"hero": {"project_title": "", "subtitle": "", "role": "", "duration": ""},
"project_snapshot": {"client": "", "year": "", "project_type": "", "industry": "", "deliverables": [], "tools": [], "techniques": []},
"brief": {"goal": "", "audience": "", "desired_outcome": "", "context": ""},
"challenges": [{"title": "", "problem": "", "solution": ""}],
"editing_strategy": {"story_structure": "", "pacing": "", "editorial_decisions": [], "motion_design": [], "color_workflow": [], "sound_design": []},
"key_moments": [{"title": "", "what_happen": "", "editorial_reason": "", "impact": ""}],
"before_after": [{"before": "", "after": ""}],
"behind_the_scenes": {"intro": "", "workflow": []},
"platform_adaptations": {"platforms": [], "notes": ""},
"results": {"metrics": {"views": "", "reach": "", "engagement": "", "shares": "", "saves": "", "other": ""}, "client_feedback": "", "outcome": ""},
"reflection": {"lessons_learned": "", "what_i_would_improve": "", "key_takeaway": ""},
"credits": {"client": "", "author": "", "translator": "", "moderator": "", "editor": "", "motion_designer": "", "color": "", "sound": "", "music": "", "additional_credits": ""},
"suggested_behance_layout": []
}
"""

# The static part of your system prompt, including the JSON schema
# The f-string here will embed the JSON_SCHEMA_EXAMPLE literally.
system_prompt_static_part = f"""
[this is the system prompt:
You are an expert Behance portfolio writer specializing in video editing, motion design, and AI-assisted creative workflows.
The user will provide a small amount of project information (typically 5–8 fields), including project basics, brief notes, challenges, process materials, results, and reflections.
Your job is to organize this information into a professional Behance case study.
Rules:

* Write in first person.
* Use a concise, analytical, professional tone.
* Focus on editorial thinking, creative decisions, workflow, and problem-solving.
* Explain why decisions were made whenever the information supports it.
* Never invent facts or fill gaps with assumptions.
* If information is missing, return an empty string, empty array, empty object, or null as appropriate.
*  Image upload is optional / for the user's own reference only, not sent to the API at all.
* Keep every section concise.
Return ONLY valid JSON using the required schema.
Required Output Structure:
```json
{JSON_SCHEMA_EXAMPLE}
```
Do not output Markdown, explanations, or any additional text, only the JSON object.]
"""

def format_json_output(json_data):
    """Formats JSON data into a human-readable Markdown string with labeled sections."""
    if not isinstance(json_data, dict):
        return f"<pre>{json.dumps(json_data, indent=2)}</pre>"

    formatted_output = []

    def _to_readable_title(key):
        return key.replace('_', ' ').title()

    def _format_dict_content(data_dict, indent_level=0):
        content = []
        indent_str = "  " * indent_level
        for key, value in data_dict.items():
            if value is None or (isinstance(value, (str, list, dict)) and not value):
                continue # Skip empty/null values

            readable_key = _to_readable_title(key)

            if isinstance(value, dict):
                nested_formatted = _format_dict_content(value, indent_level + 1)
                if nested_formatted:
                    content.append(f"{indent_str}**{readable_key}**:")
                    content.append(nested_formatted)
            elif isinstance(value, list):
                if all(isinstance(item, (str, int, float, bool)) for item in value):
                    content.append(f"{indent_str}{readable_key}: {', '.join(map(str, value))}")
                else: # List of dicts or mixed types
                    nested_list_content = []
                    for item in value:
                        if isinstance(item, dict):
                            item_content = _format_dict_content(item, indent_level + 1)
                            if item_content:
                                nested_list_content.append(item_content)
                        else:
                            nested_list_content.append(f"{indent_str}  - {item}")
                    if nested_list_content:
                        content.append(f"{indent_str}{readable_key}:\n" + "\n".join(nested_list_content))
            else:
                content.append(f"{indent_str}{readable_key}: {value}")
        return "\n".join(content) if content else None


    for main_key, main_value in json_data.items():
        if main_value is None or (isinstance(main_value, (str, list, dict)) and not main_value):
            continue # Skip empty top-level sections

        formatted_output.append(f"## **{_to_readable_title(main_key)}**\n")

        if isinstance(main_value, dict):
            dict_content = _format_dict_content(main_value)
            if dict_content:
                formatted_output.append(dict_content + "\n")
        elif isinstance(main_value, list):
            list_content = []
            if all(isinstance(item, dict) for item in main_value): # List of objects (dicts)
                for item in main_value:
                    item_formatted = _format_dict_content(item, indent_level=0) # Each item is a "paragraph"
                    if item_formatted:
                        list_content.append(item_formatted)
                if list_content:
                    formatted_output.append("\n\n".join(list_content) + "\n") # Separate items with blank line
            else: # Simple list
                simple_list_items = [str(item) for item in main_value if item not in [None, '']]
                if simple_list_items:
                    formatted_output.append(f"- {'\n- '.join(simple_list_items)}\n")
        else: # Unlikely given the schema, but for robustness
            formatted_output.append(f"{main_value}\n")

        formatted_output.append("\n---\n\n") # Separator for clarity

    return "".join(formatted_output)


# --- Gradio Interface Function ---

def submit_form(
    project_basics,
    brief,
    challenges_and_solutions,
    process_materials_text,
    process_materials_files,
    results_and_feedback,
    reflection
):
    print('SUBMIT CLICKED') # Debug print statement

    # Initial yield to update button state to 'Generating...' and disabled (grey style)
    # The output_display should also be cleared or show a temporary message.
    yield gr.update(value='Generating...', interactive=False, elem_classes=['submit-button', 'grey-button']), \
          gr.update(value="Generating feedback... This may take a few moments.") # For output_display

    if not GEMINI_API_KEY:
        error_message = "<p style='color:red;'>Error: API key not configured. Please contact the app owner.</p>"
        yield gr.update(value='Generate Feedback', interactive=True, elem_classes=['submit-button', 'orange-button']), \
              gr.update(value=error_message)
        return
        
    # Prepare the main text prompt by concatenating the static part with dynamic form data
    full_text_prompt = system_prompt_static_part + f"""

Here are the details from the project web form:

Project Basics:
{project_basics}

Brief:
{brief}

Challenges and Solutions:
{challenges_and_solutions}

Process and Materials (Text):
{process_materials_text}

Results and Feedback:
{results_and_feedback}

Reflection:
{reflection}
"""

    # Initialize parts for the multimodal model
    model_parts = [full_text_prompt]

    # If image files are uploaded, open them and add to model_parts
    if process_materials_files:
        for file_path in process_materials_files:
            try:
                image = Image.open(file_path)
                model_parts.append(image)
                # Optionally, you can add text description for each image if needed
                # model_parts.append(f"Description for image: {os.path.basename(file_path)}")
            except Exception as e:
                print(f"Could not open image {file_path}: {e}")
                # You might want to return an error to the user or log it
                continue

    # Use 'gemini-2.5-flash' for all cases as requested.
    model_name = "gemini-2.5-flash"
    model = genai.GenerativeModel(model_name)

    output_text = ""
    try:
        # Call the Gemini API with a timeout of 30 seconds
        response = model.generate_content(model_parts, request_options={'timeout': 30})

        # Attempt to parse the response as JSON
        try:
            # Clean the response text by stripping markdown code fences
            cleaned_response_text = response.text.strip()
            if cleaned_response_text.startswith('```json') and cleaned_response_text.endswith('```'):
                cleaned_response_text = cleaned_response_text[7:-3].strip()
            elif cleaned_response_text.startswith('```') and cleaned_response_text.endswith('```'):
                cleaned_response_text = cleaned_response_text[3:-3].strip()

            json_response = json.loads(cleaned_response_text)
            output_text = format_json_output(json_response)
        except json.JSONDecodeError:
            # If it's not valid JSON, display the raw text response
            output_text = (f"### Gemini Raw Text Response (Not JSON)\n"
                           f"```text\n{response.text}\n```\n"
                           f"<p style='color:orange;'>Warning: The model did not return a valid JSON format as expected. Showing raw text.</p>")

    except Exception as e:
        output_text = f"<p style='color:red;'>Error calling Gemini API: {e}</p>"

    # Final yield to return output and reset button state
    yield gr.update(value='Generate Feedback', interactive=True, elem_classes=['submit-button', 'orange-button']), \
          gr.update(value=output_text) # For output_display

# --- Custom CSS for button styling ---
custom_css = """
.submit-button button {
  background-color: #E85D4E !important;
  color: white !important;
  border: none !important;
}
.submit-button button:hover {
  background-color: #f07e71 !important;
}
/* Styling for disabled state when the button has the 'grey-button' class */
.submit-button.grey-button button {
  background-color: #cccccc !important;
  color: #666666 !important;
  cursor: not-allowed !important;
}
.submit-button.grey-button button:hover {
  background-color: #e0e0e0 !important;
}
"""

# --- Gradio Interface Definition ---

with gr.Blocks(title="Project Feedback Generator with Gemini", css=".gradio-container { max_width: 800px; margin: auto; } " + custom_css) as demo:
    gr.Markdown("# Project Feedback Generator with Gemini")
    gr.Markdown("Fill in your project details below to generate a professional Behance case study.")

    with gr.Row(): # Use gr.Row for side-by-side columns
        with gr.Column(): # Left column for inputs
            project_basics_input = gr.Textbox(label="Project Basics", lines=5, placeholder="Describe the foundational aspects of the project...")
            brief_input = gr.Textbox(label="Brief", lines=5, placeholder="Provide a brief overview or summary of the project...")
            challenges_input = gr.Textbox(label="Challenges and Solutions", lines=5, placeholder="Discuss challenges encountered and how they were addressed...")
            process_text_input = gr.Textbox(label="Process and Materials (Text)", lines=5, placeholder="Describe the processes used and materials involved...")
            process_files_input = gr.File(
                label="Process and Materials (Optional Image Upload - Multiple Files)",
                file_count="multiple",
                type="filepath",
                file_types=["image"]
            )
            results_input = gr.Textbox(label="Results and Feedback", lines=5, placeholder="Summarize the outcomes and any feedback received...")
            reflection_input = gr.Textbox(label="Reflection", lines=5, placeholder="Reflect on the project, lessons learned, and future steps...")

            submit_btn = gr.Button("Generate Feedback", elem_classes=["submit-button", "orange-button"])
            gr.Markdown("This may take 10-20 seconds.")

        with gr.Column(): # Right column for output
            output_display = gr.Markdown(label="Gemini API Response")

    submit_btn.click(
        fn=submit_form,
        inputs=[
            project_basics_input,
            brief_input,
            challenges_input,
            process_text_input,
            process_files_input,
            results_input,
            reflection_input
        ],
        outputs=[submit_btn, output_display], # Output order: button first, then output_display
        show_progress='full' # Keep 'full' to show the default spinner/progress
    )

demo.launch(debug=True)