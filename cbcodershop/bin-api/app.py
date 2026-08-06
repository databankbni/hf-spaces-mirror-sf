from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import numpy as np
import os
import duckdb
from huggingface_hub import hf_hub_download
import threading
import time

app = FastAPI(title="BIN & Vehicle & PK Lookup API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"])

# ==================== CONFIG ====================
BIN_CSV = "bin-list-data.csv"
VEH_REPO = "cbcodershop/veh"
VEH_FILE = "pk_veh_best.csv"
PK_REPO = "cbcodershop/pk"
PK_FILE = "data.parquet"

# ==================== GLOBALS ====================
df_bin = None
veh_conn = None
_veh_ready = False
_veh_loading = False
_pk_ready = False
_lock = threading.Lock()

# ==================== BIN (Pandas - Chhota hai) ====================
def get_bin_df():
    global df_bin
    if df_bin is None:
        if not os.path.exists(BIN_CSV):
            raise HTTPException(status_code=500, detail="bin-list-data.csv not found")
        df_bin = pd.read_csv(BIN_CSV, dtype=str)
    return df_bin

# ==================== VEHICLE (Pandas → DuckDB) ====================
def init_vehicle_db():
    """758MB CSV → Pandas read → DuckDB in-memory. Best of both worlds."""
    global veh_conn, _veh_ready, _veh_loading
    
    if _veh_ready or _veh_loading:
        return
    
    with _lock:
        if _veh_ready or _veh_loading:
            return
        _veh_loading = True
    
    try:
        # Step 1: Download
        if not os.path.exists(VEH_FILE):
            print("📥 Vehicle CSV download ho raha hai (758MB)...")
            hf_hub_download(
                repo_id=VEH_REPO,
                filename=VEH_FILE,
                repo_type="dataset",
                local_dir=".",
                local_dir_use_symlinks=False
            )
            print("✅ Vehicle CSV downloaded!")
        
        # Step 2: Pandas se read karo (DuckDB auto-sniff fail ho raha tha)
        print("📊 Vehicle CSV pandas se load ho raha hai...")
        start = time.time()
        df_veh = pd.read_csv(VEH_FILE, dtype=str, low_memory=False)
        print(f"✅ Pandas load: {len(df_veh):,} rows, {len(df_veh.columns)} columns in {time.time()-start:.1f}s")
        
        # Step 3: DuckDB mein dump karo (compressed + indexed)
        print("🦆 DuckDB mein convert ho raha hai...")
        veh_conn = duckdb.connect(":memory:")
        
        # Pandas DF ko DuckDB table banao
        veh_conn.execute("CREATE TABLE vehicle AS SELECT * FROM df_veh")
        
        # Indexes banao speed ke liye
        # Pehle check karo ke columns exist karte hain
        cols = [row[0] for row in veh_conn.execute("PRAGMA table_info('vehicle')").fetchall()]
        print(f"📋 Columns found: {cols}")
        
        if 'veh_no' in cols:
            veh_conn.execute("CREATE INDEX idx_veh ON vehicle(veh_no)")
        if 'cnic' in cols:
            veh_conn.execute("CREATE INDEX idx_cnic ON vehicle(cnic)")
        if 'search_cnic' in cols:
            veh_conn.execute("CREATE INDEX idx_search_cnic ON vehicle(search_cnic)")
        
        # RAM free karo
        del df_veh
        
        _veh_ready = True
        print(f"✅ Vehicle DB ready! Total time: {time.time()-start:.1f}s")
        
    except Exception as e:
        print(f"❌ Vehicle DB init failed: {e}")
        raise
    finally:
        _veh_loading = False

def get_veh_db():
    if not _veh_ready:
        init_vehicle_db()
    return veh_conn

# ==================== PK PARQUET ====================
def download_pk():
    global _pk_ready
    if _pk_ready or os.path.exists(PK_FILE):
        _pk_ready = True
        return
    
    with _lock:
        if _pk_ready or os.path.exists(PK_FILE):
            _pk_ready = True
            return
        
        print("📥 PK Parquet download ho raha hai (3.8GB)...")
        hf_hub_download(
            repo_id=PK_REPO,
            filename=PK_FILE,
            repo_type="dataset",
            local_dir=".",
            local_dir_use_symlinks=False
        )
        _pk_ready = True
        print("✅ PK Parquet ready!")

@app.on_event("startup")
def startup():
    threading.Thread(target=download_pk, daemon=True).start()

# ==================== JSON CLEANUP ====================
def clean_for_json(value):
    if pd.isna(value):
        return None
    if isinstance(value, float):
        if np.isinf(value) or np.isnan(value):
            return None
    return value

def clean_dict(d):
    return {k: clean_for_json(v) for k, v in d.items()}

# ==================== PK QUERY ====================
def query_pk(column: str, value: str):
    if not os.path.exists(PK_FILE):
        return {
            "status": "loading",
            "message": "PK dataset downloading... 2-3 min lagenge. Thodi der baad retry kar.",
            "found": False,
            "data": None
        }
    
    try:
        conn = duckdb.connect()
        sql = f"SELECT * FROM read_parquet('{PK_FILE}') WHERE {column} = ? LIMIT 1"
        result = conn.execute(sql, [value]).fetchdf()
        conn.close()
        
        if result.empty:
            return {"status": "success", "found": False, "data": None}
        return {"status": "success", "found": True, "data": clean_dict(result.iloc[0].to_dict())}
    except Exception as e:
        return {"status": "error", "found": False, "error": str(e), "data": None}

# ==================== ENDPOINTS ====================

@app.get("/")
def root():
    return {
        "message": "BIN & Vehicle & PK Data Lookup API",
        "pk_ready": os.path.exists(PK_FILE),
        "vehicle_ready": _veh_ready,
        "vehicle_loading": _veh_loading,
        "endpoints": {
            "/bin/{bin_number}": "BIN lookup",
            "/vehicle/{veh_number}": "Vehicle by number",
            "/vehicle/search/{query}": "Vehicle search",
            "/vehicle/cnic/{cnic_number}": "Vehicle by CNIC",
            "/search/phone/{phone}": "PK data by phone",
            "/search/cnic/{cnic}": "PK data by CNIC",
            "/search/name/{name}": "PK data by name"
        }
    }

# ---------- BIN ----------
@app.get("/bin/{bin_number}")
def lookup_bin(bin_number: str):
    df = get_bin_df()
    bin_number = bin_number.strip().zfill(6)
    result = df[df['BIN'] == bin_number]
    if result.empty:
        raise HTTPException(status_code=404, detail="BIN not found")
    return {"status": "success", "type": "bin", "data": clean_dict(result.iloc[0].to_dict())}

# ---------- VEHICLE (DuckDB) ----------
@app.get("/vehicle/{veh_number}")
def lookup_vehicle(veh_number: str):
    conn = get_veh_db()
    veh = veh_number.strip().upper()
    
    result = conn.execute(
        "SELECT * FROM vehicle WHERE UPPER(TRIM(veh_no)) = ? LIMIT 1", 
        [veh]
    ).fetchdf()
    
    if result.empty:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return {"status": "success", "type": "vehicle", "data": clean_dict(result.iloc[0].to_dict())}

@app.get("/vehicle/search/{query}")
def search_vehicle(query: str):
    conn = get_veh_db()
    q = query.strip().upper()
    
    result = conn.execute(
        "SELECT * FROM vehicle WHERE UPPER(TRIM(veh_no)) LIKE ? LIMIT 20",
        [f"%{q}%"]
    ).fetchdf()
    
    if result.empty:
        raise HTTPException(status_code=404, detail="No vehicles found")
    
    clean_results = [clean_dict(row.to_dict()) for _, row in result.iterrows()]
    return {"status": "success", "type": "vehicle_search", "count": len(clean_results), "data": clean_results}

@app.get("/vehicle/cnic/{cnic_number}")
def lookup_vehicle_by_cnic(cnic_number: str):
    conn = get_veh_db()
    cnic = cnic_number.strip().replace("-", "")
    
    result = conn.execute("""
        SELECT * FROM vehicle 
        WHERE REPLACE(TRIM(CAST(cnic AS VARCHAR)), '-', '') = ? 
           OR REPLACE(TRIM(CAST(search_cnic AS VARCHAR)), '-', '') = ?
    """, [cnic, cnic]).fetchdf()
    
    if result.empty:
        raise HTTPException(status_code=404, detail="No vehicle found for this CNIC")
    
    clean_results = [clean_dict(row.to_dict()) for _, row in result.iterrows()]
    return {"status": "success", "type": "vehicle_by_cnic", "count": len(clean_results), "data": clean_results}

# ---------- PK PARQUET ----------
@app.get("/search/phone/{phone}")
def search_phone(phone: str):
    return query_pk("Phone", phone)

@app.get("/search/cnic/{cnic}")
def search_cnic(cnic: str):
    return query_pk("CNIC", cnic)

@app.get("/search/name/{name}")
def search_name(name: str):
    return query_pk("Fname_1", name)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860)