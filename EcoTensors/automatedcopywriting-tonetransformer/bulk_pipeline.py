import os
import json
import time
import logging
from typing import List, Dict, Any, Tuple
from pydantic import ValidationError

from openbatch import BatchCollector, validate_batch_file
from models import MarketingCopy
from prompt_compiler import compile_prompts

logger = logging.getLogger(__name__)

def generate_bulk_jsonl(
    requests: List[Tuple[str, Tuple[str, Dict[str, Any]], str]],
    model: str,
    output_jsonl_path: str
) -> bool:
    """
    Uses openbatch.BatchCollector to generate a JSONL file with Pydantic structured outputs format.
    """
    # Remove existing file to avoid appending duplicates across runs
    if os.path.exists(output_jsonl_path):
        logger.info(f"Removing existing batch file: {output_jsonl_path}")
        os.remove(output_jsonl_path)
        
    logger.info(f"Initializing openbatch BatchCollector for file: {output_jsonl_path}")
    collector = BatchCollector(batch_file_path=output_jsonl_path)
    
    for i, (product, platform_tuple, tone) in enumerate(requests):
        platform_name, config = platform_tuple
        custom_id = f"req-{i}-{platform_name}-{tone}"
        
        # Compile prompts
        messages = compile_prompts(product, platform_tuple, tone)
        instructions = messages[0]["content"]  # System prompt
        user_input = messages[1]["content"]     # User variables & description
        
        # Add to batch using openbatch parse
        logger.info(f"Adding request {custom_id} to openbatch collector")
        collector.responses.parse(
            custom_id=custom_id,
            model=model,
            text_format=MarketingCopy,
            instructions=instructions,
            input=user_input
        )
        
    # Verify openbatch file validation
    validation_res = validate_batch_file(output_jsonl_path)
    if validation_res.is_valid:
        logger.info("Successfully validated openbatch input file structure.")
        return True
    else:
        logger.error(f"openbatch validation failed: {validation_res.errors}")
        return False

def run_local_batch_simulation(input_jsonl_path: str, output_jsonl_path: str) -> None:
    """
    Simulates the OpenAI Batch API processing offline.
    Reads input_jsonl_path, parses instructions, generates mock responses,
    and writes results to output_jsonl_path in OpenAI Batch output format.
    """
    logger.info("Running local batch simulation...")
    results = []
    
    with open(input_jsonl_path, "r", encoding="utf-8") as fin:
        for line in fin:
            if not line.strip():
                continue
            req = json.loads(line)
            custom_id = req["custom_id"]
            body = req["body"]
            # Extract variables from input for mock copy generation
            user_msg = body.get("input", "")
            
            # Simple parsing of product details from compiler output
            product = "Mock Product"
            for row in user_msg.split("\n"):
                if row.startswith("Product/Description:"):
                    product = row.replace("Product/Description:", "").strip()
                    break
            
            # Enforce platform name based on custom_id
            # custom_id format: req-{i}-{platform_name}-{tone}
            parts = custom_id.split("-")
            platform_name = parts[2] if len(parts) > 2 else "linkedin"
            
            body_text = f"Introducing {product}! A game-changer tailored to exceed your expectations. #success"
            if platform_name == "email":
                body_text = f"Dear Partner,\n\nWe are pleased to introduce {product}. We believe this matches your requirements.\n\nBest regards,\nTeam"
            elif platform_name in ["twitter", "x"]:
                body_text = f"Introducing {product}! The ultimate solution. #deal"
                
            dummy_response = {
                "platform": platform_name,
                "headline": f"Discover {product}" if platform_name != "email" else f"Update: Introducing {product}",
                "body_content": body_text,
                "call_to_action": "Click here to discover more!",
                "hashtags": [] if platform_name == "email" else ["success"] if platform_name not in ["twitter", "x"] else ["deal"],
                "character_count": len(body_text)
            }
            
            # Wrap in OpenAI Batch API output structure
            response_wrapper = {
                "id": f"batch_req_{custom_id}",
                "custom_id": custom_id,
                "response": {
                    "status_code": 200,
                    "request_id": f"mock-req-{custom_id}",
                    "body": {
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(dummy_response)
                                }
                            }
                        ]
                    }
                },
                "error": None
            }
            results.append(response_wrapper)
            
    with open(output_jsonl_path, "w", encoding="utf-8") as fout:
        for res in results:
            fout.write(json.dumps(res) + "\n")
            
    logger.info(f"Local batch simulation complete. Output written to: {output_jsonl_path}")

def parse_batch_results(output_jsonl_path: str) -> List[MarketingCopy]:
    """
    Parses downloaded batch results (simulated or real) and validates them into MarketingCopy models.
    """
    logger.info(f"Parsing batch results from: {output_jsonl_path}")
    parsed_results = []
    
    if not os.path.exists(output_jsonl_path):
        logger.error(f"Batch output file not found: {output_jsonl_path}")
        return []
        
    with open(output_jsonl_path, "r", encoding="utf-8") as fin:
        for line in fin:
            if not line.strip():
                continue
            res = json.loads(line)
            custom_id = res["custom_id"]
            
            if res.get("error"):
                logger.error(f"Error returned in batch request {custom_id}: {res['error']}")
                continue
                
            choice_content = res["response"]["body"]["choices"][0]["message"]["content"]
            try:
                data = json.loads(choice_content)
                validated = MarketingCopy(**data)
                parsed_results.append(validated)
            except json.JSONDecodeError:
                logger.error(f"Failed to decode JSON from content of request {custom_id}: {choice_content}")
            except ValidationError as ve:
                logger.error(f"Pydantic Validation failed for request {custom_id}: {choice_content}. Details: {ve}")
                
    return parsed_results
