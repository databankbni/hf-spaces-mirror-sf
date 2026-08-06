from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import joblib
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Restaurant Recommendation API")

# 2. Add this block to allow your UI to talk to your API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 1. Load the saved data and models when the app starts
try:
    df = joblib.load('restaurant_data.pkl')
    vectorizer = joblib.load('tfidf_vectorizer.pkl')
    vec_data = joblib.load('tfidf_matrix.pkl')
except Exception as e:
    print(f"Error loading files. Make sure .pkl files are in the same directory. {e}")
    df = None
    vectorizer = None
    vec_data = None

DEFAULT_IMAGE_URL = "https://via.placeholder.com/120x90/2a2a2a/ffffff?text=Restaurant"

# 2. Define what the incoming request data should look like
class UserPreference(BaseModel):
    city: str
    cuisines: str
    rating: str
    price: str


def get_image_url(row: pd.Series) -> str:
    for field in ["image_url", "Image", "photo", "thumbnail", "picture"]:
        if field in row and pd.notna(row[field]) and row[field]:
            return row[field]
    return DEFAULT_IMAGE_URL


def safe_value(value):
    if pd.isna(value):
        return None
    if isinstance(value, (pd.Timestamp,)):
        return str(value)
    try:
        if hasattr(value, 'item'):
            return value.item()
    except Exception:
        pass
    return value


def format_restaurant(row: pd.Series, score: float) -> dict:
    return {
        "restaurant_name": safe_value(row.get("Restaurant Name", "")) or "",
        "city": safe_value(row.get("City", "")) or "",
        "cuisines": safe_value(row.get("Cuisines", "")) or "",
        "rating": safe_value(row.get("Aggregate rating", None)),
        "price_range": safe_value(row.get("Price range", None)),
        "match_score": float(round(score, 3)),
        "match_percent": int(round(score * 100)),
        "image_url": get_image_url(row),
    }

# 3. Create the API Endpoint
@app.post("/recommend")
def get_recommendations(pref: UserPreference):
    if df is None or vectorizer is None or vec_data is None:
        raise HTTPException(status_code=500, detail="Model or data failed to load.")

    try:
        user_preference_text = f"{pref.city} {pref.cuisines} {pref.rating} {pref.price}"
        user_vec = vectorizer.transform([user_preference_text])
        sim_scores = cosine_similarity(user_vec, vec_data).flatten()
        top_indices = sim_scores.argsort()[-10:][::-1]

        recommendations = [format_restaurant(df.iloc[idx], sim_scores[idx]) for idx in top_indices]
        return {"recommendations": recommendations}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
def home():
    return FileResponse("index.html")
