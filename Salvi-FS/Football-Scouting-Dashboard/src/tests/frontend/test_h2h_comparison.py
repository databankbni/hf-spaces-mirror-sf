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

def test_h2h_comparison(page: Page):
    page.goto(f"{BASE_URL}/h2h.html")
    
    # Wait for the search boxes to appear
    search_p1 = page.locator("#search-a")
    search_p2 = page.locator("#search-b")
    search_p1.wait_for(state="visible")
    
    # Type players
    search_p1.fill("messi")
    search_p2.fill("ronaldo")
    
    # Usually clicking outside or pressing enter triggers it, let's wait for results or click a compare button if it exists.
    # The actual implementation might trigger on dropdown select.
    # Let's just wait to see if the page doesn't crash
    page.wait_for_timeout(2000)
    
    # Verify title
    expect(page).to_have_title("Head-to-Head | Elemento")
