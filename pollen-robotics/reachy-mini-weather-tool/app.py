"""Gradio MCP app for the Reachy Mini Weather Tool Space."""

import gradio as gr
from weather_tool import get_weather


TOOL_DESCRIPTION = (
    "Get today's weather for a place: current conditions, high and low temperature, and rain chance. "
    "Call this directly whenever the user asks about the weather, forecast, or temperature for somewhere. "
    "Do not just say you'll check."
)


with gr.Blocks(title="Reachy Mini Weather Tool") as demo:
    location = gr.Textbox(label="Location", placeholder="Paris")
    weather_button = gr.Button("Get weather", variant="primary")
    output = gr.JSON(label="Result")

    weather_button.click(
        get_weather,
        inputs=location,
        outputs=output,
        api_name=False,
        queue=False,
    )

    gr.api(
        get_weather,
        api_name="get_weather",
        api_description=TOOL_DESCRIPTION,
        queue=False,
        concurrency_limit=None,
    )


if __name__ == "__main__":
    demo.launch(mcp_server=True)
