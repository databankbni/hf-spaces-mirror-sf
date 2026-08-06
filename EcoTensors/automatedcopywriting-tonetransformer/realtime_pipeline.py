import os
import json
import asyncio
import logging
import httpx
from typing import List, Dict, Any, Tuple
from openai import AsyncOpenAI, APIConnectionError, RateLimitError
from pydantic import ValidationError
from tenacity import retry, wait_random_exponential, stop_after_attempt, retry_if_exception_type

from models import MarketingCopy, TransformedMessage
from prompt_compiler import compile_prompts, compile_transformer_prompts

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def get_token_limit_params(model_name: str) -> Dict[str, Any]:
    """
    Selects token parameter based on the Token Limit Decision Tree (Slide 7):
    - Modern Reasoning Models (o1, gpt-4o) -> max_completion_tokens (150-300)
    - Legacy / Gemini / Standard Models -> max_tokens (50-500)
    """
    model_lower = model_name.lower()
    if "o1" in model_lower or "gpt-4o" in model_lower:
        logger.info(f"Detected reasoning model '{model_name}'. Using max_completion_tokens.")
        return {"max_completion_tokens": 300}
    else:
        logger.info(f"Detected legacy/standard model '{model_name}'. Using max_tokens.")
        return {"max_tokens": 500}

# Tenacity Retry Shield (Slide 11): randomized exponential backoff
@retry(
    wait=wait_random_exponential(multiplier=1, max=8),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type((APIConnectionError, RateLimitError)),
    reraise=True
)
async def fetch_completion_with_retry(client: AsyncOpenAI, api_kwargs: Dict[str, Any]) -> Any:
    """
    Executes the completion call with retry logic for API connection and rate limit issues.
    """
    return await client.chat.completions.create(**api_kwargs)

class GeminiTemporaryError(Exception):
    """Exception raised for temporary 429/503/500 errors from Google Gemini API."""
    pass

@retry(
    wait=wait_random_exponential(multiplier=1, max=8),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type(GeminiTemporaryError),
    reraise=True
)
async def fetch_gemini_native(api_key: str, model: str, messages: List[Dict[str, str]], temp: float, top_p: float) -> str:
    """
    Directly queries Google's Gemini API v1beta endpoint using httpx,
    bypassing the buggy OpenAI SDK compatibility layer completely.
    Supported by a Tenacity Retry Shield for temporary 503 demand spikes and 429 limits.
    """
    system_instruction = ""
    contents = []
    
    for msg in messages:
        role = msg["role"]
        content = msg["content"]
        if role == "system":
            system_instruction = content
        else:
            gemini_role = "user" if role == "user" else "model"
            contents.append({
                "role": gemini_role,
                "parts": [{"text": content}]
            })
            
    payload = {
        "contents": contents,
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": temp,
            "topP": top_p
        }
    }
    if system_instruction:
        payload["systemInstruction"] = {
            "parts": [{"text": system_instruction}]
        }
        
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code != 200:
            logger.error(f"Gemini API returned error {resp.status_code}: {resp.text}")
            if resp.status_code in [429, 500, 503, 504]:
                logger.warning(f"Temporary Gemini API error {resp.status_code}. Retrying...")
                raise GeminiTemporaryError(f"Temporary Gemini API Error {resp.status_code}: {resp.text}")
            if resp.status_code == 404:
                try:
                    list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
                    list_resp = await client.get(list_url)
                    if list_resp.status_code == 200:
                        models_data = list_resp.json()
                        available = [m["name"].split("/")[-1] for m in models_data.get("models", []) if "name" in m]
                        raise ValueError(
                            f"Gemini model '{model}' not found. Your API key has access to these models: {available}. "
                            "Please check your API key's enabled models or try one from this list."
                        )
                except ValueError:
                    raise
                except Exception as le:
                    logger.error(f"Failed to list models: {le}")
            raise ValueError(f"Gemini API Error: {resp.text}")
        
        data = resp.json()
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return text
        except (KeyError, IndexError) as e:
            logger.error(f"Unexpected Gemini API response structure: {data}")
            raise ValueError("Failed to parse response from Gemini API.") from e

async def process_single_copy(
    semaphore: asyncio.Semaphore,
    client: AsyncOpenAI,
    product: str,
    platform_tuple: Tuple[str, Dict[str, Any]],
    tone: str,
    model: str,
    temp: float,
    top_p: float,
    mock_mode: bool = False,
    is_gemini: bool = False,
    gemini_key: str = None
) -> MarketingCopy:
    """
    Runs prompt compilation, calls OpenAI or native Gemini completions under a semaphore,
    and returns a validated MarketingCopy.
    """
    platform_name, config = platform_tuple
    
    # 1. Compile Prompts
    messages = compile_prompts(product, platform_tuple, tone)
    
    # 2. Mock mode if API key is not present (to allow offline evaluation)
    if mock_mode:
        await asyncio.sleep(0.5)  # Simulate network latency
        # Generate dummy copy that fits constraints
        body_text = f"Introducing {product}! Experience the ultimate solution tailored specifically for you. #success"
        if platform_name in ["twitter", "x"]:
            body_text = f"Introducing {product}! Check it out now. #success #deal"
        elif platform_name == "email":
            body_text = f"Dear Customer,\n\nWe are excited to share {product} with you. It is the ultimate choice.\n\nBest regards,\nTeam"
            
        dummy_data = {
            "platform": platform_name,
            "headline": f"Discover {product}" if platform_name != "email" else f"Exciting News: {product} is Here!",
            "body_content": body_text,
            "call_to_action": "Click here to learn more!",
            "hashtags": [] if platform_name == "email" else ["success"] if platform_name not in ["twitter", "x"] else ["success", "deal"],
            "character_count": len(body_text)
        }
        return MarketingCopy(**dummy_data)

    # 3. Direct Native Gemini Path
    if is_gemini:
        async with semaphore:
            logger.info(f"Sending request for product '{product[:20]}...' on platform '{platform_name}' via native Gemini API")
            try:
                raw_content = await fetch_gemini_native(gemini_key, model, messages, temp, top_p)
            except Exception as ge:
                err_msg = str(ge).lower()
                if "quota" in err_msg or "429" in err_msg or "exhausted" in err_msg:
                    logger.error("Gemini API rate/quota limit detected.")
                    raise ValueError(
                        "Gemini API Quota/Rate Limit Exceeded: You have reached the request limit. "
                        "Please wait a minute before retrying, or check the 'Run in Simulation Mode' checkbox to test the UI offline."
                    ) from ge
                raise ge
    # 4. Standard OpenAI / Ollama Path
    else:
        api_kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temp,
            "top_p": top_p,
            "response_format": {"type": "json_object"}
        }
        token_params = get_token_limit_params(model)
        api_kwargs.update(token_params)
        
        async with semaphore:
            logger.info(f"Sending request for product '{product[:20]}...' on platform '{platform_name}'")
            try:
                response = await fetch_completion_with_retry(client, api_kwargs)
            except RateLimitError as re:
                err_msg = str(re).lower()
                if "insufficient_quota" in err_msg or "quota" in err_msg:
                    logger.error("API quota error detected.")
                    raise ValueError(
                        "API Quota Exceeded: Your API account has no remaining credit or has reached its billing limit. "
                        "Please check your billing settings, or check the 'Run in Simulation Mode' checkbox to test the UI offline."
                    ) from re
                elif "resource_exhausted" in err_msg or "rate limit" in err_msg or "limit exceeded" in err_msg:
                    logger.error("API rate limit error detected.")
                    raise ValueError(
                        "API Rate Limit Exceeded: You have reached the request limit. "
                        "Please wait a minute before retrying, or check the 'Run in Simulation Mode' checkbox to test the UI offline."
                    ) from re
                raise re
            
        raw_content = response.choices[0].message.content
        
    # 5. Parse and Validate Response
    try:
        data = json.loads(raw_content)
        data["platform"] = platform_name
        validated_copy = MarketingCopy(**data)
        return validated_copy
    except json.JSONDecodeError as je:
        logger.error(f"Failed to decode JSON from model response: {raw_content}")
        raise ValueError(f"Model output was not valid JSON: {raw_content}") from je
    except ValidationError as ve:
        logger.error(f"Pydantic Validation failed for model response: {raw_content}")
        raise ve

async def is_ollama_running() -> bool:
    """
    Checks if Ollama is running on localhost:11434.
    """
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            resp = await client.get("http://localhost:11434/")
            return resp.status_code == 200
    except Exception:
        return False

async def get_ollama_model() -> str:
    """
    Queries local Ollama tags endpoint and retrieves the first installed model name.
    """
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            resp = await client.get("http://localhost:11434/api/tags")
            if resp.status_code == 200:
                models = resp.json().get("models", [])
                if models:
                    return models[0]["name"]
    except Exception:
        pass
    return "llama3.2:1b"

async def run_realtime_pipeline(
    requests: List[Tuple[str, Tuple[str, Dict[str, Any]], str]],
    model: str,
    temp: float,
    top_p: float,
    concurrency_limit: int,
    force_mock: bool = False
) -> List[Any]:
    """
    Orchestrates the entire batch of real-time requests using asyncio.gather with Semaphore constraints.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    gemini_key = os.environ.get("GEMINI_API_KEY")
    
    use_ollama = False
    if not force_mock and not api_key and not gemini_key:
        if await is_ollama_running():
            use_ollama = True

    is_gemini = False
    if force_mock:
        mock_mode = True
        client = None
        logger.info("Simulation Mode forced. Running offline simulation.")
    elif api_key:
        mock_mode = False
        client = AsyncOpenAI(api_key=api_key)
    elif gemini_key:
        mock_mode = False
        client = None
        is_gemini = True
        model = "gemini-2.5-flash"
        logger.info(f"GEMINI_API_KEY found. Directing requests to Google Gemini model: {model} (Native REST API)")
    elif use_ollama:
        mock_mode = False
        client = AsyncOpenAI(
            base_url="http://localhost:11434/v1",
            api_key="ollama"
        )
        local_model = await get_ollama_model()
        model = local_model
        logger.info(f"API keys not found, but local Ollama was detected. Directing requests to local model: {model}")
    else:
        mock_mode = True
        logger.warning("No API keys (OpenAI/Gemini) or local Ollama detected. Running in LOCAL SIMULATION MODE.")
        client = None
        
    semaphore = asyncio.Semaphore(concurrency_limit)
    tasks = []
    for product, platform_tuple, tone in requests:
        task = process_single_copy(
            semaphore=semaphore,
            client=client,
            product=product,
            platform_tuple=platform_tuple,
            tone=tone,
            model=model,
            temp=temp,
            top_p=top_p,
            mock_mode=mock_mode,
            is_gemini=is_gemini,
            gemini_key=gemini_key
        )
        tasks.append(task)
        
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return results

async def process_single_transformation(
    semaphore: asyncio.Semaphore,
    client: AsyncOpenAI,
    message: str,
    tone: str,
    model: str,
    temp: float,
    top_p: float,
    mock_mode: bool = False,
    is_gemini: bool = False,
    gemini_key: str = None
) -> TransformedMessage:
    """
    Runs prompt compilation, calls client completions under a semaphore,
    and returns a validated TransformedMessage.
    """
    messages = compile_transformer_prompts(message, tone)
    
    if mock_mode:
        await asyncio.sleep(0.4)
        dummy_map = {
            "professional": f"I would like to inform you that {message.lower()}",
            "friendly": f"Hey! Just wanted to let you know that {message.lower()}",
            "casual": f"Btw, {message.lower()}",
            "witty": f"Breaking news: {message}! 🚀",
            "bold": f"Here is the update: {message.upper()}",
            "creative": f"Imagine if: {message} 🌟"
        }
        transformed = dummy_map.get(tone.lower(), f"Rewritten ({tone}): {message}")
        dummy_data = {
            "original_message": message,
            "target_tone": tone,
            "transformed_message": transformed,
            "explanation": f"Modified syntax and vocabulary to fit a {tone} tone while keeping core meaning."
        }
        return TransformedMessage(**dummy_data)
        
    if is_gemini:
        async with semaphore:
            logger.info(f"Sending request for message transformation to tone '{tone}' via native Gemini API")
            try:
                raw_content = await fetch_gemini_native(gemini_key, model, messages, temp, top_p)
            except Exception as ge:
                err_msg = str(ge).lower()
                if "quota" in err_msg or "429" in err_msg or "exhausted" in err_msg:
                    logger.error("Gemini API rate/quota limit detected.")
                    raise ValueError(
                        "Gemini API Quota/Rate Limit Exceeded: You have reached the request limit. "
                        "Please wait a minute before retrying, or check the 'Run in Simulation Mode' checkbox to test the UI offline."
                    ) from ge
                raise ge
    else:
        api_kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temp,
            "top_p": top_p,
            "response_format": {"type": "json_object"}
        }
        token_params = get_token_limit_params(model)
        api_kwargs.update(token_params)
        
        async with semaphore:
            logger.info(f"Sending request for message transformation to tone '{tone}'")
            try:
                response = await fetch_completion_with_retry(client, api_kwargs)
            except RateLimitError as re:
                err_msg = str(re).lower()
                if "insufficient_quota" in err_msg or "quota" in err_msg:
                    logger.error("API quota error detected.")
                    raise ValueError(
                        "API Quota Exceeded: Your API account has no remaining credit or has reached its billing limit. "
                        "Please check your billing settings, or check the 'Run in Simulation Mode' checkbox to test the UI offline."
                    ) from re
                elif "resource_exhausted" in err_msg or "rate limit" in err_msg or "limit exceeded" in err_msg:
                    logger.error("API rate limit error detected.")
                    raise ValueError(
                        "API Rate Limit Exceeded: You have reached the request limit. "
                        "Please wait a minute before retrying, or check the 'Run in Simulation Mode' checkbox to test the UI offline."
                    ) from re
                raise re
                
        raw_content = response.choices[0].message.content
        
    try:
        data = json.loads(raw_content)
        data["original_message"] = message
        data["target_tone"] = tone
        validated = TransformedMessage(**data)
        return validated
    except json.JSONDecodeError as je:
        logger.error(f"Failed to decode JSON from model response: {raw_content}")
        raise ValueError(f"Model output was not valid JSON: {raw_content}") from je
    except ValidationError as ve:
        logger.error(f"Pydantic Validation failed for model response: {raw_content}")
        raise ve

async def run_transformer_pipeline(
    message: str,
    tones: List[str],
    model: str,
    temp: float,
    top_p: float,
    concurrency_limit: int,
    force_mock: bool = False
) -> List[Any]:
    """
    Orchestrates the entire batch of message transformations using asyncio.gather with Semaphore constraints.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    gemini_key = os.environ.get("GEMINI_API_KEY")
    
    use_ollama = False
    if not force_mock and not api_key and not gemini_key:
        if await is_ollama_running():
            use_ollama = True

    is_gemini = False
    if force_mock:
        mock_mode = True
        client = None
        logger.info("Simulation Mode forced. Running offline simulation.")
    elif api_key:
        mock_mode = False
        client = AsyncOpenAI(api_key=api_key)
    elif gemini_key:
        mock_mode = False
        client = None
        is_gemini = True
        model = "gemini-2.5-flash"
        logger.info(f"GEMINI_API_KEY found. Directing requests to Google Gemini model: {model} (Native REST API)")
    elif use_ollama:
        mock_mode = False
        client = AsyncOpenAI(
            base_url="http://localhost:11434/v1",
            api_key="ollama"
        )
        local_model = await get_ollama_model()
        model = local_model
        logger.info(f"API keys not found, but local Ollama was detected. Directing requests to local model: {model}")
    else:
        mock_mode = True
        logger.warning("No API keys (OpenAI/Gemini) or local Ollama detected. Running in LOCAL SIMULATION MODE.")
        client = None
        
    semaphore = asyncio.Semaphore(concurrency_limit)
    tasks = []
    for tone in tones:
        task = process_single_transformation(
            semaphore=semaphore,
            client=client,
            message=message,
            tone=tone,
            model=model,
            temp=temp,
            top_p=top_p,
            mock_mode=mock_mode,
            is_gemini=is_gemini,
            gemini_key=gemini_key
        )
        tasks.append(task)
        
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return results
