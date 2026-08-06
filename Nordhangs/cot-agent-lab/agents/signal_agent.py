class SignalAgent:
    def generate(self, df):
        if df is None:
            raise Exception("Keine Daten für Signale")

        print("🔄 Generiere Signale...")

        df["Signal"] = df["COT_Index"].apply(
            lambda x: "BUY" if x > 0.7 else ("SELL" if x < 0.3 else "HOLD")
        )

        print("✅ Signale generiert.")
        return df

