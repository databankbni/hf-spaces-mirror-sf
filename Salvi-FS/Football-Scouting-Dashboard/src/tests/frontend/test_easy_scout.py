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

def test_easy_scout_search(page: Page):
    page.goto(f"{BASE_URL}/report.html")
    
    # Wait for the search box
    search_input = page.locator("#player-search")
    search_input.wait_for(state="visible")
    
    # Type "souza" to test the search
    search_input.fill("souza")
    
    # Wait for dropdown to appear (this might take a few seconds due to backend processing)
    dropdown = page.locator("#search-dropdown")
    dropdown.wait_for(state="visible", timeout=15000)
    
    # Click the first search result using class selector
    first_result = dropdown.locator(".search-item").first
    first_result.wait_for(state="visible")
    first_result.click()
    
    # Wait for the player stats to populate
    # The title should change to the player's name
    player_name_header = page.locator("#r-name")
    expect(player_name_header).not_to_have_text("Player Name", timeout=15000)
    
    # Check if "Add to Shortlist" button is visible
    shortlist_btn = page.locator("#btn-shortlist")
    expect(shortlist_btn).to_be_visible()
    expect(shortlist_btn).to_have_text("Add to Shortlist")
    
    # Click "Add to Shortlist"
    shortlist_btn.click()
    
    # Modal should appear
    modal = page.locator("#shortlist-modal")
    expect(modal).to_be_visible()
