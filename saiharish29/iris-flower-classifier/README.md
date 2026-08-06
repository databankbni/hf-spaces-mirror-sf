---
title: Iris Flower Classifier
emoji: 🌸
colorFrom: green
colorTo: pink
sdk: gradio
sdk_version: 6.19.0
app_file: app.py
pinned: false
---

# 🌸 Iris Flower Classifier — My First End-to-End ML Project

This project trains a small machine learning model, hosts it for free on the
internet, and shows how any outside program can "call" it and get a prediction
back — the same basic shape used by real production ML systems, just smaller.

**Live demo:** https://huggingface.co/spaces/saiharish29/iris-flower-classifier

---

## What this project actually does

It looks at 4 measurements of a flower (sepal length, sepal width, petal
length, petal width) and predicts which of 3 species it is:
`setosa`, `versicolor`, or `virginica`.

That's it. Small, fast, visual, and a perfect way to learn the *full pipeline*
without getting lost in complexity.

---

## The big picture (in plain English)

Think of it like opening a lemonade stand:

1. **Train** — You figure out your lemonade recipe (the model learns patterns
   from data)
2. **Save** — You write the recipe down on paper (save the model as a file)
3. **Host** — You set up your stand somewhere people can find it (put the
   model on a server with a public address)
4. **Call** — People walk up and ask for lemonade, you hand it over (an
   outside program sends data to your model and gets an answer back)

Every real ML product — from spam filters to ChatGPT — follows this same
shape. The pieces just get bigger and more complex.

---

## Step 1 — Training the model

**Where:** Google Colab (free, runs in your browser, no installs needed)

**What "training" really means:** You give the computer 150 example flowers
where you *already know* the species, and the computer's algorithm
(`RandomForestClassifier`) looks for patterns connecting the measurements to
the species. It's like showing someone 150 photos of cats and dogs labeled
correctly, until they start noticing the patterns themselves.

```python
from sklearn.datasets import load_iris
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
import joblib

# Load 150 example flowers, each with 4 measurements + known species
data = load_iris()
X, y = data.data, data.target

# Split: most examples for learning, some held back to test honestly
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# Train the model — this is the "learning" step
model = RandomForestClassifier(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

# Check how well it learned, using flowers it has never seen
accuracy = model.score(X_test, y_test)
print(f"Accuracy: {accuracy:.2%}")   # came out to 96.67%

# Save the learned patterns to a file
joblib.dump(model, "iris_model.pkl")
```

**Key idea:** A trained model is just a *file full of numbers* — the learned
rules. The `.pkl` file (a "pickle" file) is Python's way of saving an object
to disk so it can be loaded again later, anywhere.

---

## Step 2 — Hosting the model

**Where:** [Hugging Face Spaces](https://huggingface.co/spaces) (free)
**Tool used:** Gradio (a Python library that turns a function into a web app
*and* an API automatically)

A Hugging Face Space is just a small free server. You give it 3 files, and it
builds and runs your app for you:

| File | Job |
|---|---|
| `iris_model.pkl` | The trained "brain" from Step 1 |
| `app.py` | Code that loads the brain and answers questions |
| `requirements.txt` | A shopping list of Python libraries the server needs to install |

**`app.py` explained line by line:**

```python
import gradio as gr
import joblib
import numpy as np

# Load the trained model — this runs ONCE when the server starts
model = joblib.load("iris_model.pkl")

species_names = ["setosa", "versicolor", "virginica"]

def predict_flower(sepal_length, sepal_width, petal_length, petal_width):
    # Package the 4 numbers the way the model expects them
    features = np.array([[sepal_length, sepal_width, petal_length, petal_width]])
    prediction = model.predict(features)[0]
    probabilities = model.predict_proba(features)[0]

    result = species_names[prediction]
    confidence = probabilities[prediction]
    return f"{result} (confidence: {confidence:.1%})"

# Gradio turns this one function into BOTH a web page AND a callable API
demo = gr.Interface(
    fn=predict_flower,
    inputs=[
        gr.Number(label="Sepal Length (cm)", value=5.1),
        gr.Number(label="Sepal Width (cm)", value=3.5),
        gr.Number(label="Petal Length (cm)", value=1.4),
        gr.Number(label="Petal Width (cm)", value=0.2),
    ],
    outputs=gr.Textbox(label="Predicted Species"),
    title="Iris Flower Classifier",
)

demo.launch()
```

**Key idea:** `gr.Interface(...)` is doing a LOT of invisible work — it builds
a web form, wires it to your function, AND exposes an API endpoint
(`/predict_flower`) that any outside program can call, all from one function
definition.

---

## Step 3 — Calling the model from outside

This is the part that proves it's a *real, callable service*, not just a web
page. We opened a **brand new, separate** Colab notebook — pretending to be
some other app on the internet that knows nothing about how the model was
built — and asked it for a prediction:

```python
!pip install gradio_client -q
from gradio_client import Client

# Connect to the hosted Space by its public name
client = Client("saiharish29/iris-flower-classifier")

result = client.predict(
    sepal_length=5.1,
    sepal_width=3.5,
    petal_length=1.4,
    petal_width=0.2,
    api_name="/predict_flower"   # found via the "API documentation" panel on the Space
)

print(result)   # → setosa (confidence: 100.0%)
```

**What's actually happening under the hood:** `client.predict(...)` sends an
HTTP request (basically a structured message over the internet) to your
Hugging Face Space. The Space runs your `predict_flower` function on its
server, and sends the answer back as the response. This is the *exact same
mechanism* used by apps on your phone talking to company servers — just with
training wheels on (the `gradio_client` library hides the raw HTTP details).

The response came back in about **22 milliseconds** — that's the real,
measured latency of a live, hosted ML model answering a request.

---

## Glossary (plain-English definitions)

| Term | What it actually means |
|---|---|
| **Model** | A file of learned patterns/rules, produced by training |
| **Training** | Showing the computer lots of labeled examples so it can find patterns |
| **Accuracy** | % of test examples the model got right |
| **`.pkl` file** | A saved Python object — here, the trained model |
| **Hosting** | Putting your model on a server with a public address so others can reach it |
| **API** | A defined way for programs to talk to each other (send data in, get data out) |
| **Endpoint** | The specific address/name of one function your API exposes (e.g. `/predict_flower`) |
| **Client** | The program making the request (the "asker") |
| **Server** | The program answering the request (the "responder") — your Hugging Face Space |
| **Latency** | How long it takes to get a response back |

---

## What I learned, end to end

```
[My computer / Colab]        [Hugging Face Space]         [Any other app]
   Train model         →        Host model            →      Call model
   Save as .pkl              (app.py + requirements      (gradio_client,
                               + .pkl file, all                or any HTTP
                               auto-built into a               request)
                               running server)
        ↓                            ↓                            ↓
   "I taught it"            "Anyone can reach it"          "I used it"
```

This is the same shape behind real-world ML products — just scaled up with
bigger models, more data, and more serious infrastructure. The core idea
never changes: **train → save → host → call.**

---

## Possible next steps

- Swap in a bigger model (e.g. an image classifier) to feel the difference in
  hosting size and speed
- Call the API using plain `requests` instead of `gradio_client`, to see the
  raw HTTP request/response underneath
- Note: free Hugging Face Spaces "sleep" after inactivity — the first call
  after a while may take 20–30 seconds to wake up. Totally normal.