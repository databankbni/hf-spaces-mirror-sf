import pandas as pd
import urllib.request
import json

class PriceData:
    def __init__(self, symbol="GC", api_key="8b3b9fee10994aae8424877d171cace3"):
        self.symbol = symbol
        self.api_key = api_key

    def load(self):
        print(f"🔧 DEBUG: PriceData.load() gestartet für Symbol {self.symbol}")

        url = (
            f"https://api.twelvedata.com/time_series?"
            f"symbol={self.symbol}&interval=1day&outputsize=5000&apikey={self.api_key}"
        )

        print("🔧 DEBUG: TwelveData URL:", url)

        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0"}
            )
            raw = urllib.request.urlopen(req).read().decode("utf-8")
            print("🔧 DEBUG: Rohdaten (erste 200 Zeichen):", raw[:200])
            data = json.loads(raw)

        except Exception as e:
            print("❌ DEBUG: HTTP-Fehler:", e)
            raise

        if "values" not in data:
            print("❌ DEBUG: 'values' fehlt:", data)
            raise Exception("Keine Preisdaten erhalten.")

        df = pd.DataFrame([
            {
                "Date": pd.to_datetime(v["datetime"]),
                "Open": float(v["open"]),
                "High": float(v["high"]),
                "Low": float(v["low"]),
                "Close": float(v["close"]),
                "Volume": float(v.get("volume", 0)),
            }
            for v in data["values"]
        ])

        df = df.sort_values("Date")

        print("🔧 DEBUG: DataFrame erstellt:", df.head())
        print("🔧 DEBUG: Anzahl Zeilen:", len(df))

        return df


