import os
import json
import gzip
import random
import time
import requests
import zstandard as zstd
import hashlib
import math
import threading
import logging
from urllib.parse import urlparse

DATA_DIR = os.environ.get("DATA_DIR", "/data")
MANIFEST_PATH = os.path.join(DATA_DIR, "manifest.json")
CHUNKS_DIR = os.path.join(DATA_DIR, "chunks")
TMP_DIR = os.path.join(DATA_DIR, "tmp")
BLOOM_PATH = os.path.join(DATA_DIR, "bloom.bin")
LOG_PATH = os.path.join(DATA_DIR, "worker.log")

CC_BASE_URL = "https://data.commoncrawl.org/"
WAT_PATHS_URL = "https://data.commoncrawl.org/crawl-data/CC-MAIN-2021-49/wat.paths.gz"

EXT_WHITELIST = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.svg'}
NEGATIVE_FILTERS = ['thumb', 'icon', 'favicon', '16x16', '32x32', 'avatar', 'sprite', 'emoji', 'badge', 'placeholder', 'tmp', 'cache']

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(CHUNKS_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("worker")

class SimpleBloomFilter:
    def __init__(self, capacity=5000000, error_rate=0.001):
        self.capacity = capacity
        self.error_rate = error_rate
        self.num_bits = int(-capacity * math.log(error_rate) / (math.log(2) ** 2))
        self.num_hashes = int(self.num_bits * math.log(2) / capacity)
        self.bit_array = bytearray((self.num_bits + 7) // 8)
        self.count = 0

    def add(self, item):
        if self.count >= self.capacity:
            return False
        
        m = hashlib.md5(item.encode('utf-8')).digest()
        h1 = int.from_bytes(m[:8], 'little')
        h2 = int.from_bytes(m[8:], 'little')

        is_new = False
        for i in range(self.num_hashes):
            digest = (h1 + i * h2) % self.num_bits
            byte_index = digest // 8
            bit_index = digest % 8
            if not (self.bit_array[byte_index] & (1 << bit_index)):
                is_new = True
                self.bit_array[byte_index] |= (1 << bit_index)

        if is_new:
            self.count += 1
        return is_new

    def save(self, filepath):
        temp_path = filepath + ".tmp"
        with open(temp_path, 'wb') as f:
            f.write(self.count.to_bytes(4, 'little'))
            f.write(self.bit_array)
        os.replace(temp_path, filepath)

    @classmethod
    def load(cls, filepath, capacity=5000000, error_rate=0.001):
        bf = cls(capacity, error_rate)
        if os.path.exists(filepath):
            with open(filepath, 'rb') as f:
                bf.count = int.from_bytes(f.read(4), 'little')
                bf.bit_array = bytearray(f.read())
        return bf

def init_manifest():
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, 'r') as f:
            return json.load(f)
    
    logger.info("Initializing manifest from Common Crawl...")
    resp = requests.get(WAT_PATHS_URL)
    wat_paths = gzip.decompress(resp.content).decode('utf-8').splitlines()
    
    segments = {}
    for path in wat_paths:
        if not path.strip(): continue
        parts = path.split('/')
        if len(parts) > 3:
            seg_id = parts[3]
            if seg_id not in segments:
                segments[seg_id] = []
            segments[seg_id].append(path)
    
    all_seg_ids = list(segments.keys())
    selected_seg_ids = random.sample(all_seg_ids, min(20, len(all_seg_ids)))
    
    manifest = {
        "segments_selected": selected_seg_ids,
        "files": {},
        "stats": {
            "processed_files": 0,
            "failed_files": 0,
            "urls_extracted": 0,
            "current_chunk": 0
        }
    }
    
    for seg in selected_seg_ids:
        for p in segments[seg]:
            manifest["files"][p] = {"status": "pending", "retries": 0}
            
    with open(MANIFEST_PATH, 'w') as f:
        json.dump(manifest, f)
    
    return manifest

def save_manifest(manifest):
    temp_path = MANIFEST_PATH + ".tmp"
    with open(temp_path, 'w') as f:
        json.dump(manifest, f)
    os.replace(temp_path, MANIFEST_PATH)

def get_domain(url):
    try:
        return urlparse(url).netloc
    except:
        return ""

def process_file(file_path, manifest, bf):
    url = CC_BASE_URL + file_path
    local_gz = os.path.join(TMP_DIR, "current.wat.gz")
    
    try:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(local_gz, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
                    
        extracted = []
        with gzip.open(local_gz, 'rt', encoding='utf-8') as f:
            for line in f:
                try:
                    record = json.loads(line)
                    envelope = record.get("Envelope", {})
                    payload_metadata = envelope.get("Payload-Metadata", {})
                    http_response = payload_metadata.get("HTTP-Response-Metadata", {})
                    html_metadata = http_response.get("HTML-Metadata", {})
                    links = html_metadata.get("Links", [])
                    
                    for link in links:
                        link_url = link.get("url", "")
                        if not link_url: continue
                        
                        _, ext = os.path.splitext(urlparse(link_url).path.lower())
                        if ext not in EXT_WHITELIST:
                            continue
                        
                        link_url_lower = link_url.lower()
                        if any(nf in link_url_lower for nf in NEGATIVE_FILTERS):
                            continue
                            
                        if bf.count >= bf.capacity:
                            raise Exception("BLOOM_FULL")
                            
                        if bf.add(link_url):
                            width = str(link.get("width", ""))
                            height = str(link.get("height", ""))
                            text = link.get("text", "").replace("\n", " ").replace("\t", " ")
                            domain = get_domain(link_url)
                            extracted.append(f"{link_url}\t{width}\t{height}\t{domain}\t{text}\n")
                            
                except Exception as e:
                    if str(e) == "BLOOM_FULL":
                        raise
                    pass
                    
        chunk_idx = manifest["stats"]["current_chunk"]
        chunk_path = os.path.join(CHUNKS_DIR, f"chunk_{chunk_idx}.tsv")
        with open(chunk_path, 'a', encoding='utf-8') as f:
            f.writelines(extracted)
            
        manifest["stats"]["urls_extracted"] += len(extracted)
        manifest["files"][file_path]["status"] = "completed"
        manifest["stats"]["processed_files"] += 1
        
        logger.info(f"Completed {file_path}: Found {len(extracted)} URLs")
        
        if os.path.exists(local_gz):
            os.remove(local_gz)
            
        return True
        
    except Exception as e:
        if str(e) == "BLOOM_FULL":
            logger.info("Bloom filter full, rolling over chunk...")
            chunk_idx = manifest["stats"]["current_chunk"]
            chunk_path = os.path.join(CHUNKS_DIR, f"chunk_{chunk_idx}.tsv")
            if os.path.exists(chunk_path):
                cctx = zstd.ZstdCompressor(level=3)
                compressed_path = chunk_path + ".zst"
                with open(chunk_path, 'rb') as f_in, open(compressed_path, 'wb') as f_out:
                    cctx.copy_stream(f_in, f_out)
                os.remove(chunk_path)
            
            bf.__init__(bf.capacity, bf.error_rate)
            manifest["stats"]["current_chunk"] += 1
            save_manifest(manifest)
            bf.save(BLOOM_PATH)
            
            return False
            
        else:
            logger.error(f"Error processing {file_path}: {e}")
            manifest["files"][file_path]["retries"] += 1
            if manifest["files"][file_path]["retries"] >= 3:
                manifest["files"][file_path]["status"] = "failed"
                manifest["stats"]["failed_files"] += 1
            return False

def worker_loop():
    logger.info("Starting worker loop...")
    manifest = init_manifest()
    bf = SimpleBloomFilter.load(BLOOM_PATH)
    
    last_snapshot = time.time()
    
    while True:
        pending_files = [p for p, d in manifest["files"].items() if d["status"] == "pending"]
        if not pending_files:
            logger.info("All files processed!")
            break
            
        file_path = pending_files[0]
        manifest["files"][file_path]["status"] = "in_progress"
        save_manifest(manifest)
        
        logger.info(f"Processing {file_path}...")
        success = process_file(file_path, manifest, bf)
        
        if success or manifest["files"][file_path]["status"] == "failed":
            save_manifest(manifest)
            
        if time.time() - last_snapshot > 6 * 3600:
            logger.info("Snapshotting Bloom Filter...")
            bf.save(BLOOM_PATH)
            last_snapshot = time.time()
            
        time.sleep(1)

def start_worker():
    thread = threading.Thread(target=worker_loop, daemon=True)
    thread.start()

if __name__ == "__main__":
    worker_loop()
