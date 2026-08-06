import os
import sys
import asyncio
import logging
import pandas as pd
from typing import List, Tuple, Dict, Any

from cli import parse_arguments, platform_converter
from models import MarketingCopy
from realtime_pipeline import run_realtime_pipeline
from bulk_pipeline import generate_bulk_jsonl, run_local_batch_simulation, parse_batch_results

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def print_result_card(copy: MarketingCopy) -> None:
    """
    Prints a beautiful visual card in the terminal containing the generated copy and its metrics.
    """
    border = "=" * 60
    header = f" COPYWRITING RESULT FOR: {copy.platform.upper()} "
    padded_header = f" {header} ".center(60, "=")
    
    print("\n" + padded_header)
    print(f" Headline/Subject : {copy.headline}")
    print(f" Character Count  : {copy.character_count} characters")
    if copy.hashtags:
        print(f" Hashtags         : {', '.join(copy.hashtags)}")
    print("-" * 60)
    print(copy.body_content)
    print("-" * 60)
    print(f" Call To Action   : {copy.call_to_action}")
    print(border + "\n")

def load_requests(args) -> List[Tuple[str, Tuple[str, Dict[str, Any]], str]]:
    """
    Loads requests from either CLI arguments or an ingestion CSV.
    """
    requests = []
    
    # 1. Ingest from CSV
    if args.csv:
        if not os.path.exists(args.csv):
            logger.error(f"CSV file not found: {args.csv}")
            sys.exit(1)
            
        logger.info(f"Reading batch requests from CSV: {args.csv}")
        try:
            df = pd.read_csv(args.csv)
            required_cols = {"product", "platform", "tone"}
            missing_cols = required_cols - set(df.columns)
            if missing_cols:
                logger.error(f"CSV is missing required columns: {missing_cols}")
                sys.exit(1)
                
            for idx, row in df.iterrows():
                product = str(row["product"]).strip()
                plat_raw = str(row["platform"]).strip()
                tone = str(row["tone"]).strip()
                
                try:
                    # Validate and convert platform name using the custom CLI parser converter
                    platform_tuple = platform_converter(plat_raw)
                    requests.append((product, platform_tuple, tone))
                except Exception as e:
                    logger.warning(f"Skipping CSV row {idx+1} due to error: {e}")
                    
        except Exception as e:
            logger.error(f"Failed to read CSV: {e}")
            sys.exit(1)
            
    # 2. Ingest from CLI arguments
    else:
        if not args.product:
            logger.error("No input source provided. Specify either -p/--product or -c/--csv.")
            sys.exit(1)
        if not args.platforms:
            logger.error("No target platforms specified. Specify at least one using the custom +a flag (e.g., +a instagram).")
            sys.exit(1)
            
        for platform_tuple in args.platforms:
            requests.append((args.product, platform_tuple, args.tone))
            
    return requests

async def main_async():
    args = parse_arguments()
    requests = load_requests(args)
    
    if not requests:
        logger.error("No valid copywriting requests loaded.")
        sys.exit(1)
        
    logger.info(f"Loaded {len(requests)} copywriting requests.")
    
    if args.mode == "realtime":
        logger.info(f"Routing through Real-time Async Pipeline (Model: {args.model}, Concurrency Limit: {args.concurrency})")
        results = await run_realtime_pipeline(
            requests=requests,
            model=args.model,
            temp=args.temp,
            top_p=args.top_p,
            concurrency_limit=args.concurrency
        )
        
        # Display results
        success_count = 0
        for i, res in enumerate(results):
            if isinstance(res, Exception):
                logger.error(f"Request {i+1} failed: {res}")
            elif isinstance(res, MarketingCopy):
                print_result_card(res)
                success_count += 1
            else:
                logger.error(f"Request {i+1} returned unexpected result: {res}")
                
        logger.info(f"Real-time pipeline finished. Successfully generated {success_count}/{len(requests)} copies.")
        
    elif args.mode == "batch":
        logger.info(f"Routing through Bulk Processing Pipeline (Model: {args.model})")
        input_jsonl = "batch_input.jsonl"
        output_jsonl = "batch_output.jsonl"
        
        # 1. Compile and save using openbatch collector
        success = generate_bulk_jsonl(requests, args.model, input_jsonl)
        if not success:
            logger.error("Failed to generate and validate openbatch input JSONL.")
            sys.exit(1)
            
        logger.info(f"Successfully generated openbatch file: {input_jsonl}")
        
        # 2. Process batch (simulated or real upload)
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            logger.warning("No OPENAI_API_KEY detected. Running Local Simulation Mode for bulk processing.")
            run_local_batch_simulation(input_jsonl, output_jsonl)
        else:
            logger.info("OPENAI_API_KEY detected. You can submit the generated JSONL file to OpenAI Batch API.")
            logger.info("Executing local simulation to display immediate results locally.")
            run_local_batch_simulation(input_jsonl, output_jsonl)
            
        # 3. Parse and print results
        batch_results = parse_batch_results(output_jsonl)
        for res in batch_results:
            print_result_card(res)
            
        logger.info(f"Bulk pipeline finished. Processed {len(batch_results)} copies from {output_jsonl}.")

if __name__ == "__main__":
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.info("Execution interrupted by user.")
        sys.exit(0)
