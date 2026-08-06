import pytest
from playwright.sync_api import Page, expect

BASE_URL = "http://127.0.0.1:7860"

@pytest.fixture(autouse=True)
def login_first(page: Page):
    # Log in before running navigation tests
    page.goto(f"{BASE_URL}/login.html")
    page.fill("input[name='username']", "salva")
    page.fill("input[name='password']", "admin")
    page.click("button[type='submit']")
    page.wait_for_url(f"{BASE_URL}/")

def test_hub_navigation(page: Page):
    page.goto(f"{BASE_URL}/index.html")
    expect(page).to_have_title("Elemento Hub | Sports Management")
    
    page.goto(f"{BASE_URL}/report.html")
    expect(page).to_have_title("Easy Scouting Report v3.0")
    
    page.goto(f"{BASE_URL}/som_engine.html")
    expect(page).to_have_title("SOM Player Similarity Search")
    
    page.goto(f"{BASE_URL}/data_scouting.html")
    expect(page).to_have_title("Data Scouting | Top Tables")
    
    page.goto(f"{BASE_URL}/moneyball.html")
    expect(page).to_have_title("Moneyball Engine | Elemento")

    page.goto(f"{BASE_URL}/shortlist.html")
    expect(page).to_have_title("My Shortlist | Elemento")
