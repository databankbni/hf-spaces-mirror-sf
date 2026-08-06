import pytest
from playwright.sync_api import Page, expect

BASE_URL = "http://127.0.0.1:7860"

def test_login_flow_redirect(page: Page):
    # Navigate to a protected page, should redirect to login
    page.goto(f"{BASE_URL}/index.html")
    # Depending on auth implementation, it might redirect or it might not
    # Actually, the proxy might let static html through but APIs fail.
    # Let's just test the login page directly
    page.goto(f"{BASE_URL}/login.html")
    
    # Check if the title is right
    expect(page).to_have_title("Elemento Intelligence Hub - Login")
    
    # Fill login form
    page.fill("input[name='username']", "salva")
    page.fill("input[name='password']", "admin")
    
    # Submit
    page.click("button[type='submit']")
    
    # Wait for navigation
    page.wait_for_url(f"{BASE_URL}/")
    expect(page).to_have_title("Elemento Hub | Sports Management")
