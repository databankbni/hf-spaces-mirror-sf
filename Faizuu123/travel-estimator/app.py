import gradio as gr
from google import genai
from pydantic import BaseModel
from typing import List
import re
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
import tempfile
import os


# ==========================
# GEMINI RESPONSE SCHEMA
# ==========================

class TravelPlanSchema(BaseModel):
    flight_cost: str
    train_cost: str
    bus_cost: str

    hotel_per_night: str
    food_per_day: str

    famous_places: List[str]
    famous_food: List[str]

    best_time_to_visit: str
    weather_info: str

    packing_tips: List[str]
    safety_tips: List[str]

    hotel_recommendations: List[str]

    itinerary: List[str]

    travel_time_summary: str


# ==========================
# PDF CREATOR
# ==========================

def create_pdf(text: str):
    pdf_path = os.path.join(tempfile.gettempdir(), "travel_plan.pdf")

    doc = SimpleDocTemplate(pdf_path)
    styles = getSampleStyleSheet()

    content = [
        Paragraph("Travel Planner Pro", styles["Title"]),
        Spacer(1, 12),
        Paragraph(text.replace("\n", "<br/>"), styles["BodyText"]),
    ]

    doc.build(content)
    return pdf_path


# ==========================
# PRICE CLEANER
# ==========================

def clean_price(value):
    if value is None:
        return 0

    value = str(value)

    numbers = re.findall(r"\d+", value.replace(",", ""))
    if not numbers:
        return 0

    return float("".join(numbers))


# ==========================
# MAIN FUNCTION
# ==========================

def generate_trip(origin, destination, days, persons, travel_style):
    # Pulls directly from Settings -> Variables and secrets
    api_key = os.environ.get("GEMINI_API_KEY")
    
    if not api_key:
        return (
            "❌ Error: GEMINI_API_KEY is missing from Settings secrets.",
            "",
            "",
            "",
            "",
            None,
        )

    try:
        client = genai.Client(api_key=api_key.strip())

        prompt = f"""
Create a complete travel plan.

Origin: {origin}
Destination: {destination}

Travelers: {persons}
Days: {days}

Travel Style: {travel_style}

Return ALL prices in Indian Rupees (₹).

IMPORTANT:

For hotel_per_night and food_per_day return ONLY NUMBERS.

Example:

hotel_per_night: 5000
food_per_day: 1200

Do NOT return:

₹5000/night
Approx 5000
5000 INR

Include:

- flight cost
- train cost
- bus cost
- hotel cost
- food cost
- weather information
- best time to visit
- famous places
- famous foods
- packing tips
- safety tips
- hotel recommendations
- day-wise itinerary
- travel time summary
"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": TravelPlanSchema,
            },
        )

        data = response.parsed.model_dump()
        print("\n===== GEMINI RESPONSE =====")
        print(data)
        print("===========================\n")

    except Exception as e:
        return f"Error: {e}", "", "", "", "", None

    hotel_rate = clean_price(data["hotel_per_night"])
    food_rate = clean_price(data["food_per_day"])
    flight = clean_price(data.get("flight_cost", 0))
    train = clean_price(data.get("train_cost", 0))
    bus = clean_price(data.get("bus_cost", 0))

    total_flight_trip = flight * int(persons)
    total_train_trip = train * int(persons)
    total_bus_trip = bus * int(persons)

    total_hotel = hotel_rate * int(days) * int(persons)
    total_food = food_rate * int(days) * int(persons)
    total_budget = total_hotel + total_food

    transit_output = f"""
# 🧳 Travel Options

✈️ Flight Cost:
{data.get("flight_cost", "N/A")}

🚆 Train Cost:
{data.get("train_cost", "N/A")}

🚌 Bus Cost:
{data.get("bus_cost", "N/A")}

⏱ Travel Summary

{data.get("travel_time_summary", "N/A")}
"""

    budget_output = f"""
# 💰 Budget Overview

👥 Travelers:
{persons}

🏨 Hotel Cost:
₹{hotel_rate:,.0f} per night

🍔 Food Cost:
₹{food_rate:,.0f} per day

🏨 Total Hotel Cost:
₹{total_hotel:,.0f}

🍔 Total Food Cost:
₹{total_food:,.0f}

━━━━━━━━━━━━━━━━━━

🧮 Estimated Budget

₹{total_budget:,.0f}

(Transport not included)
"""

    places = "\n".join([f"- 📍 {place}" for place in data.get("famous_places", [])])
    foods = "\n".join([f"- 🍲 {food}" for food in data.get("famous_food", [])])

    guide_output = f"""
# 🗺️ Attractions

{places}

# 🍽 Famous Food

{foods}
"""

    packing = "\n".join([f"- 🎒 {tip}" for tip in data.get("packing_tips", [])])
    safety = "\n".join([f"- 🛡 {tip}" for tip in data.get("safety_tips", [])])
    hotels = "\n".join(
        [f"- 🏨 {tip}" for tip in data.get("hotel_recommendations", [])]
    )

    tips_output = f"""
# 🌤 Weather

{data.get("weather_info", "N/A")}

# 📅 Best Time To Visit

{data.get("best_time_to_visit", "N/A")}

# 🎒 Packing Tips

{packing}

# 🛡 Safety Tips

{safety}

# 🏨 Recommended Hotels

{hotels}
"""

    itinerary = "\n".join([f"- 📅 {day}" for day in data.get("itinerary", [])])
    itinerary_output = f"""
# 🗓 Day Wise Itinerary

{itinerary}
"""

    full_text = f"""

TRAVEL PLAN

Origin: {origin}
Destination: {destination}

{transit_output}

{budget_output}

{guide_output}

{tips_output}

{itinerary_output}

"""

    pdf_file = create_pdf(full_text)

    return (
        transit_output,
        budget_output,
        guide_output,
        tips_output,
        itinerary_output,
        pdf_file,
    )


# ==========================
# UI
# ==========================

with gr.Blocks(theme=gr.themes.Soft(), title="Travel Planner Pro") as demo:
    gr.Markdown(
        """
# ✈️ Travel Planner Pro

Get:
✅ Flight Costs | ✅ Train Costs | ✅ Bus Costs | ✅ Budget Estimation | ✅ Weather | ✅ Packing Tips | ✅ Safety Tips | ✅ Hotel Recommendations | ✅ Famous Places | ✅ Famous Foods | ✅ Day Wise Itinerary | ✅ PDF Download
"""
    )

    with gr.Row():
        with gr.Column(scale=1):
            # API Input Component has been safely deleted from here!
            origin = gr.Textbox(label="📍 Origin", placeholder="Mumbai")
            destination = gr.Textbox(label="🌍 Destination", placeholder="Paris")

            days = gr.Slider(
                minimum=1,
                maximum=100,
                value=5,
                step=1,
                label="📅 Trip Days",
            )

            persons = gr.Slider(
                minimum=1,
                maximum=50,
                value=2,
                step=1,
                label="👨‍👩‍👧‍👦 Travelers",
            )

            travel_style = gr.Radio(
                choices=["Budget", "Comfort", "Luxury"],
                value="Comfort",
                label="🏨 Travel Style",
            )

            generate_btn = gr.Button(
                "🚀 Generate Travel Plan", variant="primary"
            )

        with gr.Column(scale=2):
            out_transit = gr.Markdown()
            out_budget = gr.Markdown()
            out_guide = gr.Markdown()
            out_tips = gr.Markdown()
            out_itinerary = gr.Markdown()

            pdf_output = gr.File(label="📄 Download Travel Plan PDF")

    generate_btn.click(
        fn=generate_trip,
        inputs=[origin, destination, days, persons, travel_style],
        outputs=[
            out_transit,
            out_budget,
            out_guide,
            out_tips,
            out_itinerary,
            pdf_output,
        ],
    )


# ==========================
# RUN APP
# ==========================

if __name__ == "__main__":
    demo.launch(share=True, debug=True)