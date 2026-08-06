import argparse
from models import PLATFORM_LIMITS

def platform_converter(value: str) -> tuple[str, dict]:
    """
    Custom type converter for argparse.
    Converts a platform name string into a structured tuple: (platform_name, constraints_dict).
    """
    val_lower = value.lower().strip()
    
    # Platform-specific guidelines and constraints
    valid_platforms = {
        "instagram": {
            "limit": PLATFORM_LIMITS["instagram"],
            "max_hashtags": 10,
            "style": "Highly engaging, visually descriptive, utilizes emojis, friendly/social tone, avoids formal intros.",
            "requires_subject": False
        },
        "linkedin": {
            "limit": PLATFORM_LIMITS["linkedin"],
            "max_hashtags": 5,
            "style": "Professional, value-driven, structured with clear line breaks/bullets, networking-focused tone.",
            "requires_subject": False
        },
        "email": {
            "limit": PLATFORM_LIMITS["email"],
            "max_hashtags": 0,
            "style": "Structured email layout: clear Subject Line, formal/semi-formal greeting, body paragraphs, and professional signature/CTA.",
            "requires_subject": True
        },
        "twitter": {
            "limit": PLATFORM_LIMITS["twitter"],
            "max_hashtags": 2,
            "style": "Ultra-concise, character-efficient, starts with a punchy hook, includes direct CTA.",
            "requires_subject": False
        },
        "x": {
            "limit": PLATFORM_LIMITS["x"],
            "max_hashtags": 2,
            "style": "Ultra-concise, character-efficient, starts with a punchy hook, includes direct CTA.",
            "requires_subject": False
        }
    }
    
    if val_lower not in valid_platforms:
        raise argparse.ArgumentTypeError(
            f"Unsupported platform '{value}'. Choose from: {list(valid_platforms.keys())}"
        )
        
    return val_lower, valid_platforms[val_lower]

def parse_arguments() -> argparse.Namespace:
    """
    Initializes argparse with prefix_chars='-+' and parses optional standard and custom action arguments.
    """
    parser = argparse.ArgumentParser(
        description="Automated Copywriting & Tone Transformer CLI",
        prefix_chars='-+'
    )
    
    # Standard optional flags (prefixed with '-')
    parser.add_argument(
        '-p', '--product',
        type=str,
        help="The name or description of the product/service to write copy for."
    )
    
    parser.add_argument(
        '-t', '--tone',
        type=str,
        default="witty",
        help="The target tone of voice (e.g. witty, professional, bold, empathetic, educational). Default: witty."
    )
    
    parser.add_argument(
        '-c', '--csv',
        type=str,
        help="Path to an ingestion CSV file containing bulk inputs (columns: product, tone, platform)."
    )
    
    parser.add_argument(
        '--mode',
        choices=["realtime", "batch"],
        default="realtime",
        help="Execution pipeline. 'realtime' runs async requests immediately. 'batch' uses openbatch to queue for bulk. Default: realtime."
    )
    
    parser.add_argument(
        '--temp',
        type=float,
        default=0.7,
        help="Temperature parameter for generation creativity. Default: 0.7."
    )
    
    parser.add_argument(
        '--top-p',
        type=float,
        default=0.9,
        help="Top-P inference parameter. Default: 0.9."
    )
    
    parser.add_argument(
        '--concurrency',
        type=int,
        default=10,
        help="Maximum concurrent network requests for the real-time async pipeline. Default: 10."
    )
    
    parser.add_argument(
        '--model',
        type=str,
        default="gpt-4o-mini",
        help="OpenAI Model ID to target. Default: gpt-4o-mini."
    )
    
    # Custom action flags (prefixed with '+')
    # Use action='append' to allow specifying multiple target platforms (e.g. +a instagram +a linkedin)
    parser.add_argument(
        '+a', '++add-platform',
        type=platform_converter,
        action='append',
        dest='platforms',
        help="Add a target platform for copywriting (e.g. +a instagram, +a linkedin, +a email, +a twitter)."
    )
    
    return parser.parse_args()
