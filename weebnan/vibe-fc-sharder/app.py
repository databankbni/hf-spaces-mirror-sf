import gradio as gr
import os
import time
import shutil
import json
import requests
import duckdb
import threading
from huggingface_hub import HfApi

LOG_FILE = "/tmp/sharder_logs.txt"
if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, "w") as f:
        f.write("===== FIFA Vibe FC Sharder Worker (Single-Pass Mode) =====\n")

def log_status(message):
    timestamp = time.strftime('%H:%M:%S')
    formatted = f"[{timestamp}] {message}"
    print(formatted, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(formatted + "\n")

def read_logs():
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r") as f:
            lines = f.readlines()
        return "".join(lines[-35:])
    return ""

def run_single_pass_sharding():
    # Wait for Gradio to bind its port first
    time.sleep(5)

    HF_TOKEN = os.environ.get("HF_TOKEN")
    HF_REPO_ID = "weebnan/spotify_audio_features_partitioned"

    if not HF_TOKEN:
        log_status("Error: HF_TOKEN environment variable not set. Exiting.")
        return

    api = HfApi(token=HF_TOKEN)
    log_status("Starting background single-pass sharder and consolidation worker...")

    local_output_dir = "/tmp/sharded_spotify_lake"
    
    # Clean up local folders
    shutil.rmtree(local_output_dir, ignore_errors=True)

    # 1. Build list of 10 source parquet files
    source_urls = [
        f"https://huggingface.co/datasets/ozefe/spotify_audio_features/resolve/main/data/spotify_audio_features_{i}.parquet"
        for i in range(10)
    ]
    log_status("Configured 10 source URLs from ozefe/spotify_audio_features.")

    # 2. Run single COPY statement using DuckDB
    log_status("Partitioning all 10 source files in a single pass using DuckDB...")
    try:
        con = duckdb.connect()
        con.execute("INSTALL httpfs; LOAD httpfs;")
        
        # Partition all 10 files in a single pass to local_output_dir
        con.execute(f"""
            COPY (
                SELECT *, LOWER(SUBSTR(id, 1, 2)) AS partition_key
                FROM read_parquet({source_urls})
            ) TO '{local_output_dir}' (
                FORMAT PARQUET,
                PARTITION_BY (partition_key)
            );
        """)
        con.close()
        log_status("DuckDB partitioning statement finished successfully.")
    except Exception as e:
        log_status(f"Error during DuckDB partitioning: {e}")
        return

    # 3. Rename output parquet files to data.parquet for deterministic routing
    log_status("Renaming and consolidating output parquet files to deterministic 'data.parquet'...")
    try:
        partition_dirs = [d for d in os.listdir(local_output_dir) if d.startswith("partition_key=")]
        log_status(f"Found {len(partition_dirs)} partitions to consolidate.")
        
        for idx, part_dir in enumerate(sorted(partition_dirs)):
            part_path = os.path.join(local_output_dir, part_dir)
            files = [f for f in os.listdir(part_path) if f.endswith(".parquet")]
            
            if len(files) == 1:
                os.rename(os.path.join(part_path, files[0]), os.path.join(part_path, "data.parquet"))
            elif len(files) > 1:
                # If there are multiple files (due to parallel DuckDB threads), merge them into one
                temp_merge = os.path.join(part_path, "temp_merge.parquet")
                con_merge = duckdb.connect()
                con_merge.execute(f"""
                    COPY (
                        SELECT * FROM '{part_path.replace('\\', '/')}/*.parquet'
                    ) TO '{temp_merge.replace('\\', '/')}' (FORMAT PARQUET);
                """)
                con_merge.close()
                
                # Delete old part files
                for f in files:
                    os.remove(os.path.join(part_path, f))
                # Rename the merged file to data.parquet
                os.rename(temp_merge, os.path.join(part_path, "data.parquet"))
                
            if (idx + 1) % 100 == 0 or (idx + 1) == len(partition_dirs):
                log_status(f"Consolidated and renamed files for {idx + 1}/{len(partition_dirs)} partitions...")
                
        log_status("Renaming and consolidation completed successfully.")
    except Exception as e:
        log_status(f"Error renaming sharded files: {e}")
        return

    # 4. Upload sharded directory to Hugging Face (single commit)
    log_status("Uploading consolidated partitioned folder to Hugging Face...")
    try:
        api.upload_folder(
            folder_path=local_output_dir,
            repo_id=HF_REPO_ID,
            repo_type="dataset",
            delete_patterns="partition_key=*" # Delete all old partitions to ensure clean state
        )
        log_status("Upload and remote clean-up completed successfully!")
    except Exception as e:
        log_status(f"Error uploading partitioned folder: {e}")
        return

    # 5. Clean up local directories
    shutil.rmtree(local_output_dir, ignore_errors=True)
    log_status("Local temporary directories cleaned up. Single-pass sharder worker finished successfully!")

# Start background single-pass sharder thread automatically
thread = threading.Thread(target=run_single_pass_sharding, daemon=True)
thread.start()

# Gradio Interface
with gr.Blocks(title="FIFA Vibe FC - Dataset Single-Pass Sharder") as demo:
    gr.Markdown("# FIFA Vibe FC - Dataset Single-Pass Sharder")
    gr.Markdown("Single-pass partitioning and consolidation is running automatically in the background of this Hugging Face Space.")

    logs_txt = gr.Textbox(value=read_logs(), label="Activity Log", lines=20, max_lines=35, interactive=False)
    refresh_btn = gr.Button("Refresh Logs")
    refresh_btn.click(read_logs, outputs=[logs_txt])

demo.queue().launch()
