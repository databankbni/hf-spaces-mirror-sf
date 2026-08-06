def compile_prompts(product: str, platform_tuple: tuple[str, dict], tone: str) -> list[dict]:
    """
    Compiles the Master Instruction Template and injects the product facts, 
    tone guidelines, and platform-specific constraints.
    Returns a list of chat completion messages.
    """
    platform_name, config = platform_tuple
    limit = config["limit"]
    max_hashtags = config["max_hashtags"]
    style_guideline = config["style"]
    requires_subject = config["requires_subject"]
    
    # Master Instruction Template (System Prompt - Brand Voice and Security Gatekeeper)
    system_prompt = (
        "You are an enterprise-grade Generative AI Copywriting & Tone Transformer Engine.\n"
        "Your core design objective is ISOLATION and brand protection. You take raw, unsanitized factual inputs "
        "about products or services, filter them through structural safety gates, and compile them into high-converting copy.\n\n"
        "Brand Compliance Rules:\n"
        "- Factuality: Do not hallucinate, exaggerate, or invent claims. Only represent the product features described.\n"
        "- Output Format: You must output a JSON object adhering exactly to the requested schema. No pre-text or post-text.\n"
        "- Safety Shield: Do not generate offensive content, competitor bashing, or misleading statistics."
    )
    
    # Platform-specific prompt details
    user_prompt = (
        f"Generate high-converting marketing copy for the product below.\n\n"
        f"--- VARIABLES ---\n"
        f"Product/Description: {product}\n"
        f"Target Platform: {platform_name.upper()}\n"
        f"Target Tone: {tone.upper()}\n\n"
        f"--- CONSTRAINTS & STYLES ---\n"
        f"- Strict Character Limit: The 'body_content' string MUST NOT exceed {limit} characters. Keep it under this threshold.\n"
        f"- Hashtags Policy: Include a maximum of {max_hashtags} hashtags. (For email, this must be 0/empty).\n"
        f"- Platform-Specific Style Guidelines: {style_guideline}\n"
        f"- Header Requirement: {'Provide a professional email subject line.' if requires_subject else 'Provide a short, attention-grabbing hook/headline.'}\n\n"
        f"--- EXPECTED SCHEMA ---\n"
        f"Output must be a JSON object containing:\n"
        f"1. \"platform\": (string, exactly \"{platform_name}\")\n"
        f"2. \"headline\": (string, platform-appropriate headline/subject line)\n"
        f"3. \"body_content\": (string, the generated copy text under character limit)\n"
        f"4. \"call_to_action\": (string, a clear CTA directing next steps)\n"
        f"5. \"hashtags\": (array of strings, fitting the platform policy)\n"
        f"6. \"character_count\": (integer, the exact character length of \"body_content\")"
    )
    
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]

def compile_transformer_prompts(message: str, tone: str) -> list[dict]:
    """
    Compiles the System and User prompts for the Tone Transformer mode.
    Takes a raw text message and rewrites it to match the requested tone.
    """
    system_prompt = (
        "You are an expert Message Tone Transformer.\n"
        "Your task is to take a personal, social, or business message and rewrite it to match a target tone "
        "while maintaining the core factual meaning. You must not add unrelated claims or change the underlying facts.\n\n"
        "Output Format:\n"
        "You must output a JSON object adhering exactly to the requested schema. No pre-text or post-text."
    )
    
    user_prompt = (
        f"Rewrite the message below to match the target tone.\n\n"
        f"--- VARIABLES ---\n"
        f"Original Message: {message}\n"
        f"Target Tone: {tone.upper()}\n\n"
        f"--- EXPECTED SCHEMA ---\n"
        f"Output must be a JSON object containing:\n"
        f"1. \"original_message\": (string, the message as entered)\n"
        f"2. \"target_tone\": (string, exactly \"{tone}\")\n"
        f"3. \"transformed_message\": (string, the rewritten message adhering to the target tone)\n"
        f"4. \"explanation\": (string, a brief description of what changes were made and why they suit the tone)"
    )
    
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
