import pandas as pd

def compute_cot_index(df: pd.DataFrame) -> pd.DataFrame:
    """
    Berechnet NonCommLong, NonCommShort, NonCommNet und normalisierten COT_Index.
    Implementierung vermeidet DataFrame-Fragmentierung durch Erzeugung neuer Spalten
    in einem separaten DataFrame und anschließendes pd.concat.
    """

    # Sicherstellen, dass benötigte Spalten existieren; falls nicht, mit 0 auffüllen
    required = [
        "M_Money_Positions_Long_All", "M_Money_Positions_Short_All",
        "Other_Rept_Positions_Long_All", "Other_Rept_Positions_Short_All"
    ]
    for col in required:
        if col not in df.columns:
            df[col] = 0.0

    # Konvertiere auf float (falls noch nicht)
    for col in required:
        try:
            df[col] = pd.to_numeric(df[col].fillna(0), errors="coerce").fillna(0.0)
        except Exception:
            df[col] = df[col].fillna(0.0)

    # Erzeuge neue Spalten in einem separaten DataFrame (vermeidet Fragmentierung)
    new_cols = pd.DataFrame({
        "NonCommLong": df["M_Money_Positions_Long_All"] + df["Other_Rept_Positions_Long_All"],
        "NonCommShort": df["M_Money_Positions_Short_All"] + df["Other_Rept_Positions_Short_All"],
    }, index=df.index)

    # Füge die neuen Spalten in einem Rutsch an
    df = pd.concat([df, new_cols], axis=1)

    # Berechne Netto und Index
    df["NonCommNet"] = df["NonCommLong"] - df["NonCommShort"]

    # Normalisierung: falls konstante Werte, setze neutralen Fallback
    min_val = df["NonCommNet"].min()
    max_val = df["NonCommNet"].max()
    if pd.isna(min_val) or pd.isna(max_val) or max_val == min_val:
        df["COT_Index"] = 0.5
    else:
        df["COT_Index"] = (df["NonCommNet"] - min_val) / (max_val - min_val)

    # Optional: Kopie zurückgeben, um Fragmentierung im aufrufenden Scope zu vermeiden
    return df.copy()


