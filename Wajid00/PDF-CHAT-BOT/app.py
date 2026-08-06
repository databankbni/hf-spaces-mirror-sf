import os
import re
import gradio as gr
import chromadb

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_groq import ChatGroq

# --------------------
# Load PDF
# --------------------
loader = PyPDFLoader("python-ai.pdf")
docs = loader.load()

# --------------------
# Clean Text
# --------------------
def clean_text(text):
    text = re.sub(r"-\n", "", text)
    text = re.sub(r"\n", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

for doc in docs:
    doc.page_content = clean_text(doc.page_content)

# --------------------
# Split
# --------------------
splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=100
)

texts = splitter.split_documents(docs)

# --------------------
# Embeddings
# --------------------
embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

client = chromadb.Client()

vectorstore = Chroma(
    client=client,
    collection_name="pdf_chat",
    embedding_function=embeddings,
)

vectorstore.add_documents(texts)

retriever = vectorstore.as_retriever(
    search_kwargs={"k":3}
)

# --------------------
# LLM
# --------------------
llm = ChatGroq(
    groq_api_key=os.getenv("GROQ_API_KEY"),
    model_name="llama-3.3-70b-versatile",
    temperature=0
)

# --------------------
# Chat Function
# --------------------
def chat(question):

    docs = retriever.invoke(question)

    context = "\n\n".join(
        doc.page_content for doc in docs
    )

    prompt = f"""
Use ONLY the context below.

Context:
{context}

Question:
{question}

Answer:
"""

    response = llm.invoke(prompt)

    return response.content

# --------------------
# Gradio
# --------------------
demo = gr.Interface(
    fn=chat,
    inputs=gr.Textbox(
        lines=2,
        placeholder="Ask anything about the PDF..."
    ),
    outputs="text",
    title="PDF ChatBot"
)

demo.launch(server_name="0.0.0.0", server_port=7860)
