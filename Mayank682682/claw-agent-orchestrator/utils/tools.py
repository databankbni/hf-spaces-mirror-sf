"""
Advanced Tool Registry with Stealth Browser & File Downloads
"""
import os
import json
import asyncio
import subprocess
import logging
import httpx
from typing import Dict, Any
from playwright.async_api import async_playwright

logger = logging.getLogger("scorpion.tools")

WORKSPACE = "/app/workspace"
os.makedirs(WORKSPACE, exist_ok=True)

# Global Playwright instance
browser_instance = None
context_instance = None
page_instance = None

async def get_browser():
    global browser_instance, context_instance, page_instance
    if browser_instance is None:
        pw = await async_playwright().start()
        # Stealth args to bypass basic bot detection
        browser_instance = await pw.chromium.launch(
            headless=True, 
            args=[
                '--no-sandbox', 
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled',
                '--disable-gpu',
                '--disable-web-security'
            ]
        )
        context_instance = await browser_instance.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="en-US"
        )
        # Inject stealth script to hide webdriver property
        await context_instance.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = { runtime: {} };
        """)
        page_instance = await context_instance.new_page()
    return page_instance

# --- TOOL SCHEMAS ---
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for real-time information, news, or facts.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "advanced_scrape",
            "description": "Scrape full text content from a URL using a headless browser. Handles JS-heavy sites.",
            "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_navigate",
            "description": "Navigate the stealth browser to a URL.",
            "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_click",
            "description": "Click an element using CSS selector.",
            "parameters": {"type": "object", "properties": {"selector": {"type": "string"}}, "required": ["selector"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_fill",
            "description": "Type text into an input field.",
            "parameters": {"type": "object", "properties": {"selector": {"type": "string"}, "text": {"type": "string"}}, "required": ["selector", "text"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_get_text",
            "description": "Get all visible text from the current page.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "download_file_from_web",
            "description": "Download a file from a URL and save it to the workspace. Supports PDF, ZIP, images, etc.",
            "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "filename": {"type": "string"}}, "required": ["url", "filename"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_workspace_files",
            "description": "List all files currently available in the workspace for download.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "execute_python",
            "description": "Execute Python code.",
            "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "execute_bash",
            "description": "Execute a bash command.",
            "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "file_write",
            "description": "Write content to a file in the workspace.",
            "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "content": {"type": "string"}}, "required": ["filename", "content"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_pdf",
            "description": "Create a PDF document and save it to the workspace.",
            "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "content": {"type": "string"}}, "required": ["filename", "content"]}
        }
    }
]

# --- TOOL IMPLEMENTATIONS ---

async def web_search(query: str) -> str:
    from duckduckgo_search import DDGS
    try:
        with DDGS() as ddgs:
            results = [r for r in ddgs.text(query, max_results=5)]
        return json.dumps(results, indent=2)
    except Exception as e:
        return f"Search failed: {str(e)}"

async def advanced_scrape(url: str) -> str:
    try:
        page = await get_browser()
        await page.goto(url, wait_until="networkidle", timeout=20000)
        # Remove scripts/styles for cleaner text
        await page.evaluate("""() => {
            document.querySelectorAll('script, style, nav, footer, header').forEach(e => e.remove());
        }""")
        text = await page.inner_text("body")
        return text[:4000]
    except Exception as e:
        return f"Scrape failed: {str(e)}"

async def browser_navigate(url: str) -> str:
    try:
        page = await get_browser()
        await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        return f"Navigated to {url}. Title: {await page.title()}"
    except Exception as e:
        return f"Navigation failed: {str(e)}"

async def browser_click(selector: str) -> str:
    try:
        page = await get_browser()
        await page.click(selector, timeout=5000)
        await page.wait_for_timeout(1000) # Wait for action to complete
        return f"Clicked: {selector}"
    except Exception as e:
        return f"Click failed: {str(e)}"

async def browser_fill(selector: str, text: str) -> str:
    try:
        page = await get_browser()
        await page.fill(selector, text, timeout=5000)
        return f"Filled {selector}"
    except Exception as e:
        return f"Fill failed: {str(e)}"

async def browser_get_text() -> str:
    try:
        page = await get_browser()
        return (await page.inner_text("body"))[:3000]
    except Exception as e:
        return f"Get text failed: {str(e)}"

async def download_file_from_web(url: str, filename: str) -> str:
    try:
        filepath = os.path.join(WORKSPACE, filename)
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            with open(filepath, "wb") as f:
                f.write(resp.content)
        return f"Downloaded successfully to workspace. [Download: {filename}](/download/{filename})"
    except Exception as e:
        return f"Download failed: {str(e)}"

async def list_workspace_files() -> str:
    try:
        files = os.listdir(WORKSPACE)
        if not files:
            return "Workspace is empty."
        # Format as markdown links for the UI to render
        links = "\n".join([f"- [Download: {f}](/download/{f})" for f in files])
        return f"Available files:\n{links}"
    except Exception as e:
        return f"List failed: {str(e)}"

async def execute_python(code: str) -> str:
    try:
        script_path = os.path.join(WORKSPACE, "temp_script.py")
        with open(script_path, "w") as f:
            f.write(code)
        result = subprocess.run(["python3", script_path], capture_output=True, text=True, timeout=30, cwd=WORKSPACE)
        output = result.stdout if result.stdout else result.stderr
        return output[:2000] if output else "Executed successfully."
    except Exception as e:
        return f"Python failed: {str(e)}"

async def execute_bash(command: str) -> str:
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30, cwd=WORKSPACE)
        output = result.stdout if result.stdout else result.stderr
        return output[:2000] if output else "Command executed."
    except Exception as e:
        return f"Bash failed: {str(e)}"

async def file_write(filename: str, content: str) -> str:
    try:
        filepath = os.path.join(WORKSPACE, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return f"File saved. [Download: {filename}](/download/{filename})"
    except Exception as e:
        return f"Write failed: {str(e)}"

async def create_pdf(filename: str, content: str) -> str:
    try:
        filepath = os.path.join(WORKSPACE, filename)
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
        c = canvas.Canvas(filepath, pagesize=letter)
        width, height = letter
        y = height - 50
        c.setFont("Helvetica", 12)
        for line in content.split('\n'):
            if y < 50:
                c.showPage()
                c.setFont("Helvetica", 12)
                y = height - 50
            c.drawString(50, y, line)
            y -= 20
        c.save()
        return f"PDF created. [Download: {filename}](/download/{filename})"
    except Exception as e:
        return f"PDF failed: {str(e)}"

TOOL_MAP = {
    "web_search": web_search, "advanced_scrape": advanced_scrape,
    "browser_navigate": browser_navigate, "browser_click": browser_click,
    "browser_fill": browser_fill, "browser_get_text": browser_get_text,
    "download_file_from_web": download_file_from_web, "list_workspace_files": list_workspace_files,
    "execute_python": execute_python, "execute_bash": execute_bash,
    "file_write": file_write, "create_pdf": create_pdf
}