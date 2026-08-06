class BacktestAgent:
    def run(self, df):
        print("🔄 Starte Backtest mit echten Preisen...")

        balance = 10000
        position = None
        entry_price = None

        for _, row in df.iterrows():
            signal = row["Signal"]
            price = row["Price"]

            if signal == "BUY" and position is None:
                position = balance
                entry_price = price

            elif signal == "SELL" and position is not None:
                # Gewinn/Verlust berechnen
                pnl = (price - entry_price) / entry_price
                balance *= (1 + pnl)
                position = None
                entry_price = None

        print("🏁 Backtest abgeschlossen.")
        return round(balance, 2)

