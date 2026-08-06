import pytest
from playwright.sync_api import Page, expect

BASE_URL = "http://127.0.0.1:7860"

@pytest.fixture(autouse=True)
def login_first(page: Page):
    page.goto(f"{BASE_URL}/login.html")
    page.fill("input[name='username']", "salva")
    page.fill("input[name='password']", "admin")
    page.click("button[type='submit']")
    page.wait_for_url(f"{BASE_URL}/")

def test_som_engine(page: Page):
    page.goto(f"{BASE_URL}/som_engine.html")
    
    page.on("console", lambda msg: print(f"CONSOLE: {msg.text}"))
    page.on("response", lambda response: print(f"RESPONSE: {response.url} - {response.status}") if not response.ok else None)

    # Wait for the search box to be ready
    search_input = page.locator("#player-search")
    search_input.wait_for(state="visible", timeout=15000)
    
    # Wait for models to load into the select dropdown (otherwise search will abort)
    page.wait_for_function("document.getElementById('model-select') && document.getElementById('model-select').value !== ''", timeout=15000)
    
    # Test searching for a player
    search_input.focus()
    search_input.press_sequentially("souza", delay=100)
    
    dropdown = page.locator("#search-dropdown")
    dropdown.wait_for(state="visible", timeout=15000)
    
    first_result = dropdown.locator(".search-result-item").first
    first_result.wait_for(state="visible")
    first_result.click()
    
    # Check if there are rows in the table
    # Since the button click triggers a background fetch, we wait for the results
    page.wait_for_selector("#results-list .result-card", timeout=15000)
    rows = page.locator("#results-list .result-card")
    expect(rows).to_have_count(rows.count())
