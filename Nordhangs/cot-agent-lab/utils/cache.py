import os
import pandas as pd
from datetime import datetime

def load_cache(path):
    if os.path.exists(path):
        return pd.read_csv(path)
    return None

def save_cache(df, path):
    df.to_csv(path, index=False)

def cache_is_fresh(path):
    if not os.path.exists(path):
        return False
    modified = datetime.fromtimestamp(os.path.getmtime(path))
    return modified.date() == datetime.now().date()
