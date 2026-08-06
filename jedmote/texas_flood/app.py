import os
import yaml
import pyoxigraph
from openai import OpenAI
import gradio as gr

# ── Load API key from environment (set as HF Space secret) ──────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY not found in environment.")

client = OpenAI(api_key=OPENAI_API_KEY)

# ── Load YAML resources ──────────────────────────────────────────────────────
with open("prompt_guidelines2.yml", "r") as f:
    prompt_guidelines = yaml.safe_load(f)

with open("schema_prototype2.yml", "r") as f:
    schema_prototype = yaml.safe_load(f)

# ── Load RDF graph into Oxigraph at startup ──────────────────────────────────
store = pyoxigraph.Store()
store.load(path="texas_flood2.ttl", format=pyoxigraph.RdfFormat.TURTLE)

print(f"Graph loaded: {len(store)} triples.")

# ── System prompt ────────────────────────────────────────────────────────────
SYSTEM_PROMPT = f"""
You are a SPARQL assistant for the Texas Flood Systems Knowledge Graph.

Prompt Guidelines:
{prompt_guidelines}

Schema:
{schema_prototype}

Generate valid SPARQL only. Do not provide explanations or markdown fences.
Return only the raw SPARQL query string.
"""

# ── SPARQL generator ─────────────────────────────────────────────────────────
def generate_sparql(question: str) -> str:
    response = client.responses.create(
        model="gpt-5-mini",
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question}
        ]
    )
    return response.output_text.strip()

# ── Run SPARQL against Oxigraph ──────────────────────────────────────────────
def run_sparql(query: str) -> list[dict]:
    """Execute SPARQL SELECT and return list of row dicts."""
    solutions = store.query(query)
    variables = solutions.variables
    results = []
    for row in solutions:
        record = {}
        for var in variables:
            val = row[var]
            if val is None:
                record[str(var)] = None
            elif isinstance(val, pyoxigraph.Literal):
                record[str(var)] = val.value
            else:
                record[str(var)] = str(val)
        results.append(record)
    return results

# ── Main query pipeline with streaming interpretation ────────────────────────
def query_kg(question: str):
    try:
        # Step 1: Generate SPARQL (not streamed — needed before query can run)
        sparql = generate_sparql(question)
        yield sparql, [], "Running query..."

        # Step 2: Execute against Oxigraph
        results = run_sparql(sparql)
        yield sparql, [], "Interpreting results..."

        # Step 3: Interpret results
        interpretation_prompt = f"""
You are a social science analyst interpreting results from the
Texas Flood Systems Knowledge Graph.
User Question:
{question}
SPARQL Query:
{sparql}
Results:
{results}
Your task:
1. Directly answer the user's question.
2. Summarize the most important findings.
3. Mention notable counties, declarations, or events only when present in the results.
4. Explain rates versus counts only when relevant.
5. Mention limitations only when they materially affect interpretation.
6. Do not suggest additional analyses unless explicitly requested.
Response style:
- Prefer 1 short paragraph.
- Maximum 150 words.
- For simple count questions, answer in 1–3 sentences.
- For rankings or comparisons, answer in 1 short paragraph plus 2–3 bullet points.
- Focus on findings, not caveats.
- Do not repeat the entire results table.
"""
        response = client.responses.create(
            model="gpt-5-mini",
            input=[{"role": "system", "content": interpretation_prompt}]
        )
        answer = response.output_text.strip()
        yield sparql, results, answer

    except SyntaxError as e:
        yield f"SPARQL syntax error:\n{e}", [], "Query could not be executed."
    except Exception as e:
        yield f"Error:\n{e}", [], "An error occurred."

# ── Gradio interface ─────────────────────────────────────────────────────────
DATASETS = """
## Current Datasets

### Storm Events
National Weather Service Storm Events Database

Contains: flood events, fatalities and injuries, property and crop damage,
event narratives, and temporal information.

### FEMA Disaster Declarations
Contains: disaster declarations, incident types, declaration dates,
Public Assistance (PA), Individual Assistance (IA), Hazard Mitigation (HM),
and county designations.

### American Community Survey (ACS)
Contains county-level indicators related to population, income, poverty,
housing, SNAP participation, internet access, education, and vehicle
availability.

### NWS Watches and Warnings
National Weather Service VTEC flood and flash flood warnings for Texas
counties, sourced from the Iowa Environmental Mesonet (IEM).

Contains: Flash Flood Warnings (FF) and Flood Warnings (FA), issuing office,
issuance and expiration times, emergency designations, and duration of warnings. Covers 2023-2025.
County-based warnings only.

### Integration Strategy

The graph integrates all datasets through shared county entities:

Storm Events
    ↓
  County
    ↓
    ACS

FEMA
    ↓
  County
    ↓
    ACS

NWS Warnings
    ↓
  County
    ↓
    ACS

This allows users to explore relationships across hazards, vulnerability,
demographics, and emergency management.
"""

SUGGESTED_QUERIES = """
## Suggested Queries

### Storm Events
- Which counties experienced the most flood events?
- Which flood events caused the most direct deaths?

### FEMA
- How many FEMA disaster declarations are represented?
- Which declarations were associated with hurricanes?

### ACS
- Which counties have the highest poverty rates?
- Which counties have the highest broadband access rates?

### NWS Warnings
- Which counties received the most flood and flash flood warnings?
- Which counties received flash flood emergency warnings?

### Cross-Dataset Analysis
- Which counties have frequent NWS warnings and high poverty rates?
- Which counties have both NWS warnings and FEMA declarations?
- Which counties with high flood activity also have large elderly populations?
- Which counties received FEMA assistance and have low broadband access?
- Which counties have NWS warnings, FEMA declarations, and high mobile home rates?
- Which counties with frequent warnings also have high vehicle access deficits?

### Analytical Questions
- Do counties with longer average NWS warning durations also report higher deaths per flood event?
- Are counties with frequent emergency-designated warnings disproportionately low-income compared to counties with standard warnings?
- Has NWS warning frequency increased relative to FEMA declaration frequency over 2023-2025, and in which counties is that gap widest?
- Among the most vulnerable counties (using the vulnerability construct), which also rank low on resilience indicators — identifying a compounding risk profile?
- Which counties experienced flash flood warnings without a corresponding FEMA declaration, and what does their vulnerability profile look like?


"""

with gr.Blocks(title="Texas Flood Systems Knowledge Graph") as demo:

    gr.Markdown("""
# Texas Flood Systems Knowledge Graph (2023-2025)

This prototype demonstrates an ontology-grounded knowledge graph integrating
multiple Texas flood-related datasets through shared county entities.  This is a research prototype only to be used for testing purposes.
""")

    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown(DATASETS)
        with gr.Column(scale=1):
            gr.Markdown(SUGGESTED_QUERIES)

    question = gr.Textbox(
        label="Ask a Question",
        placeholder="Which counties have frequent NWS warnings and high poverty rates?"
    )

    submit = gr.Button("Run Query")

    sparql_output = gr.Code(label="Generated SPARQL")
    results_output = gr.JSON(label="Raw Results")
    answer_output = gr.Textbox(label="Analytical Interpretation", lines=12)

    submit.click(
        fn=query_kg,
        inputs=question,
        outputs=[sparql_output, results_output, answer_output]
    )

demo.queue()
demo.launch(ssr_mode=False)
