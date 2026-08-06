import pandas as pd

def cot_extremes(df: pd.DataFrame, commodity_code):
    """
    Liefert eine formatierte COT-Analyse für den angegebenen Commodity-Code.
    Robust gegenüber Code als String oder Int; prüft erforderliche Spalten.
    """

    if "CFTC_Commodity_Code" not in df.columns:
        return "Fehlende Spalte CFTC_Commodity_Code im DataFrame."

    code_str = str(commodity_code)
    try:
        code_int = int(commodity_code)
    except Exception:
        code_int = None

    # Filter als String-Vergleich (sicher) und als Int-Fallback
    sub = df[df["CFTC_Commodity_Code"].astype(str) == code_str]
    if sub.empty and code_int is not None:
        sub = df[df["CFTC_Commodity_Code"] == code_int]

    if sub.empty:
        return f"Keine Daten für Commodity-Code {commodity_code}"

    last = sub.sort_values("Report_Date_as_YYYY-MM-DD").iloc[-1]

    # Sicherheitschecks
    required_cols = [
        "Prod_Merc_Positions_Long_All", "Prod_Merc_Positions_Short_All",
        "M_Money_Positions_Long_All", "M_Money_Positions_Short_All"
    ]
    for col in required_cols:
        if col not in last.index:
            return f"Fehlende Spalte {col} in Datensatz."

    # Berechnungen (als int für saubere Anzeige)
    try:
        comm_net = int(last["Prod_Merc_Positions_Long_All"]) - int(last["Prod_Merc_Positions_Short_All"])
    except Exception:
        comm_net = float(last["Prod_Merc_Positions_Long_All"]) - float(last["Prod_Merc_Positions_Short_All"])

    try:
        mm_net = int(last["M_Money_Positions_Long_All"]) - int(last["M_Money_Positions_Short_All"])
    except Exception:
        mm_net = float(last["M_Money_Positions_Long_All"]) - float(last["M_Money_Positions_Short_All"])

    cot_index = last.get("COT_Index", None)
    if pd.isna(cot_index):
        cot_index = None

    # Interpretation: COT_Index ist 0..1; Extremgrenzen 0.8 / 0.2
    if cot_index is None:
        extreme = "Kein COT-Index berechnet"
        cot_display = "n/a"
    else:
        cot_display = round(float(cot_index), 4)
        if cot_index >= 0.8:
            extreme = "🔥 EXTREM LONG (bullish)"
        elif cot_index <= 0.2:
            extreme = "❄️ EXTREM SHORT (bearish)"
        else:
            extreme = "Neutral"

    return (
        f"📊 **COT-Analyse für Commodity {commodity_code}**\n"
        f"- Commercials Netto: {comm_net}\n"
        f"- Managed Money Netto: {mm_net}\n"
        f"- COT-Index: {cot_display}\n"
        f"- Extremposition: {extreme}\n"
    )


def debug_find_commodity_codes(df, keyword="WHEAT"):
    """
    Liefert eine einfache, paketfreie Texttabelle mit allen Market_and_Exchange_Names
    und zugehörigen CFTC_Commodity_Code, die das Keyword enthalten.
    Vermeidet Abhängigkeit von 'tabulate'.
    """
    if "Market_and_Exchange_Names" not in df.columns or "CFTC_Commodity_Code" not in df.columns:
        return "Fehlende Spalten in DataFrame."

    sub = df[df["Market_and_Exchange_Names"].str.contains(keyword, case=False, na=False)]
    if sub.empty:
        return f"Keine Treffer für Keyword '{keyword}' gefunden."

    debug_df = sub[["Market_and_Exchange_Names", "CFTC_Commodity_Code"]].drop_duplicates()

    lines = ["🔍 Gefundene Commodity-Codes", "-" * 80]
    header = f"{'Market_and_Exchange_Names':60} | {'CFTC_Commodity_Code'}"
    lines.append(header)
    lines.append("-" * 80)
    for _, row in debug_df.iterrows():
        name = str(row["Market_and_Exchange_Names"])
        code = str(row["CFTC_Commodity_Code"])
        if len(name) > 60:
            name = name[:57] + "..."
        lines.append(f"{name:60} | {code}")
    return "\n".join(lines)
