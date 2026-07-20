import os
import json
from playwright.sync_api import sync_playwright, Page
from ats_modules.greenhouse import fill_greenhouse_form
from ats_modules.lever import fill_lever_form
from ats_modules.google_form import fill_google_form

def get_profile() -> dict:
    """Reads and returns the profile configuration."""
    base_dir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
    profile_path = os.path.join(base_dir, 'profile.json')
    if not os.path.exists(profile_path):
        # Fallback to look for profile.json.example if profile.json is not created yet (for testing)
        alt_path = os.path.join(base_dir, 'profile.json.example')
        if os.path.exists(alt_path):
            profile_path = alt_path
        else:
            raise FileNotFoundError(f"Profile configuration file not found at {profile_path}")
    with open(profile_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def fill_job_form(page: Page, url: str, platform: str) -> dict:
    """Dispatches form filling to the correct ATS module based on the platform."""
    profile = get_profile()
    print(f"Navigating to {url}...")
    page.goto(url)
    
    # Let the page load completely (use domcontentloaded as networkidle hangs on some tracking/analytics scripts)
    page.wait_for_load_state("domcontentloaded")
    
    if platform == "greenhouse":
        result = fill_greenhouse_form(page, profile)
    elif platform == "lever":
        result = fill_lever_form(page, profile)
    elif platform == "google_form":
        result = fill_google_form(page, profile)
    else:
        result = {
            "success": False,
            "filled": [],
            "unfilled": [],
            "required_missing": [],
            "error": f"Platform '{platform}' is not supported for auto-fill in v1."
        }
        
    # Take screenshot of the result
    os.makedirs('logs/screenshots', exist_ok=True)
    # Clean url to make a safe filename
    safe_name = "".join(x for x in url if x.isalnum() or x in ('-', '_')).strip()[:100]
    screenshot_path = f"logs/screenshots/{safe_name}.png"
    try:
        page.screenshot(path=screenshot_path)
        result["screenshot"] = screenshot_path
    except Exception as e:
        print(f"Failed to capture screenshot: {e}")
        result["screenshot"] = None
        
    return result

if __name__ == '__main__':
    # Test runner
    import sys
    test_url = sys.argv[1] if len(sys.argv) > 1 else "https://boards.greenhouse.io/acme/jobs/123456"
    test_platform = sys.argv[2] if len(sys.argv) > 2 else "greenhouse"
    
    print(f"Testing Form Fill Stage standalone on {test_url} ({test_platform})...")
    with sync_playwright() as p:
        # Launch headful so we can see it
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        try:
            res = fill_job_form(page, test_url, test_platform)
            print("Fill results:")
            print(json.dumps(res, indent=2))
            input("Press Enter to close browser...")
        except Exception as e:
            print("Error during test run:", e)
        finally:
            browser.close()
