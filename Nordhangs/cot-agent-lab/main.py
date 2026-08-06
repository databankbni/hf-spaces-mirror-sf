from agents.data_agent import COTDataAgent
from agents.cot_agent import COTIndexAgent
from agents.signal_agent import SignalAgent
from agents.backtest_agent import BacktestAgent
from utils.price_data import PriceData
from agents.data_merger import DataMerger

def run():
    print("🔧 DEBUG: run() gestartet")

    # COT-Daten laden
    print("📥 DEBUG: Lade COT-Daten...")
    cot_raw = COTDataAgent().fetch()
    print(f"🔧 DEBUG: COT-Daten geladen: {len(cot_raw)} Zeilen")

    # COT-Index berechnen
    print("📊 DEBUG: Berechne COT-Index...")
    cot = COTIndexAgent().compute_index(cot_raw)
    print(f"🔧 DEBUG: COT-Index fertig: {cot.columns.tolist()}")

    # Preisdaten laden
    print("📈 DEBUG: Lade Preisdaten über Alpha Vantage...")
    try:
        prices = PriceData(symbol="GC", api_key="DEIN_KEY").load()
        print(f"🔧 DEBUG: Preisdaten geladen: {len(prices)} Zeilen")
        print(f"🔧 DEBUG: Preis-Spalten: {prices.columns.tolist()}")
    except Exception as e:
        print("❌ DEBUG: Fehler beim Laden der Preisdaten:", e)
        return "Fehler beim Laden der Preisdaten"

    # Merge
    print("🔗 DEBUG: Führe COT + Preise zusammen...")
    try:
        merged = DataMerger().merge(cot, prices)
        print(f"🔧 DEBUG: Merge fertig: {len(merged)} Zeilen")
        print(f"🔧 DEBUG: Merge-Spalten: {merged.columns.tolist()}")
    except Exception as e:
        print("❌ DEBUG: Fehler beim Mergen:", e)
        return "Fehler beim Mergen"

    # Signale
    print("⚡ DEBUG: Generiere Signale...")
    try:
        signals = SignalAgent().generate(merged)
        print(f"🔧 DEBUG: Signale generiert: {len(signals)} Zeilen")
    except Exception as e:
        print("❌ DEBUG: Fehler beim Generieren der Signale:", e)
        return "Fehler beim Generieren der Signale"

    # Backtest
    print("🏁 DEBUG: Starte Backtest...")
    try:
        result = BacktestAgent().run(signals)
        print("🎉 DEBUG: Backtest Ergebnis:", result)
    except Exception as e:
        print("❌ DEBUG: Fehler im Backtest:", e)
        return "Fehler im Backtest"

    return result
