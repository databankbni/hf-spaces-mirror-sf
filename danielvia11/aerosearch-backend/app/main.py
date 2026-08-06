from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import search, manuales

app = FastAPI(title="Motor de Búsqueda - Manuales Aeronáuticos")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://aerosearch-tau.vercel.app",
        "http://localhost:5173",
    ],
    allow_methods=["GET"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    print("✅ AeroSearch backend iniciado — usando Pinecone como base vectorial.")

app.include_router(search.router)
app.include_router(manuales.router)

@app.get("/")
def inicio():
    return {"mensaje": "Motor de búsqueda aeronáutico activo"}