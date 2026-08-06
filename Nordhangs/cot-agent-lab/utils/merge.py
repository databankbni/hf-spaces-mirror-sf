import pandas as pd

class DataMerger:
    def merge(self, cot_df, price_df):
        print("🔄 Führe COT- und Preisdaten zusammen...")

        if cot_df is None or price_df is None:
            raise Exception("Fehlende Daten für Merge")

        # Beide DataFrames haben jetzt eine Date-Spalte
        cot_df["Date"] = pd.to_datetime(cot_df["Date"], errors="coerce")
        price_df["Date"] = pd.to_datetime(price_df["Date"], errors="coerce")

        merged = pd.merge(price_df, cot_df, on="Date", how="inner")

        if merged.empty:
            raise Exception("Keine gemeinsamen Datenpunkte gefunden")

        print("✅ Daten erfolgreich zusammengeführt.")
        return merged

