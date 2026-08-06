import pandas as pd
import io
import zipfile
import requests
from utils.cot_index import compute_cot_index

CFTC_ZIP_URL = "https://www.cftc.gov/files/dea/history/fut_disagg_txt_2024.zip"
CSV_NAME_IN_ZIP = "f_year.txt"

class COTDataAgent:
    def __init__(self, url=CFTC_ZIP_URL):
        self.url = url

    def fetch(self):
        # Lade ZIP (Hugging Face Space erlaubt ausgehende HTTPs)
        r = requests.get(self.url, timeout=30)
        r.raise_for_status()
        z = zipfile.ZipFile(io.BytesIO(r.content))
        if CSV_NAME_IN_ZIP not in z.namelist():
            # Fallback: nimm erste txt/csv Datei
            candidates = [n for n in z.namelist() if n.lower().endswith((".txt", ".csv"))]
            if not candidates:
                raise RuntimeError("Keine CSV/TXT Datei im ZIP gefunden.")
            csv_name = candidates[0]
        else:
            csv_name = CSV_NAME_IN_ZIP

        with z.open(csv_name) as f:
            # CFTC liefert oft pipe- oder comma-separierte Dateien; Pandas kann das erraten
            df = pd.read_csv(f, sep=",", dtype=str, low_memory=False)
        # Spalten bereinigen: Trim whitespace
        df.columns = [c.strip() for c in df.columns]

        # Konvertiere numerische Spalten, wo sinnvoll
        num_cols = [c for c in df.columns if any(k in c for k in ["Positions", "Open_Interest", "Change_in", "Pct_of"])]
        for col in num_cols:
            try:
                df[col] = pd.to_numeric(df[col].str.replace(",", "").fillna("0"), errors="coerce").fillna(0).astype(float)
            except Exception:
                pass

        # Datumsspalte sicherstellen
        if "Report_Date_as_YYYY-MM-DD" in df.columns:
            df["Report_Date_as_YYYY-MM-DD"] = pd.to_datetime(df["Report_Date_as_YYYY-MM-DD"], errors="coerce")
        # Berechne COT Index Spalten
        df = compute_cot_index(df)
        return df

