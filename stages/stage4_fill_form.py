import os
import json
from playwright.sync_api import sync_playwright, Page
from ats_modules.greenhouse import fill_greenhouse_form
from ats_modules.lever import fill_lever_form

def get_profile() -> dict:
    """Reads and returns the profile configuration."""
    profile_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'profile.json')
    if not os.path.exists(profile_path):
        raise FileNotFoundError(f"Profile configuration file not found at {profile_path}")
    with open(profile_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def fill_job_form(page: Page, url: str, platform: str) -> dict:
    """Dispatches form filling to the correct ATS module based on the platform."""
    profile = get_profile()
    print(f"Navigating to {url}...")
    page.goto(url)
    
    # Let the page load completely
    page.wait_for_load_state("networkidle")
    
    if platform == "greenhouse":
        result = fill_greenhouse_form(page, profile)
    elif platform == "lever":
        result = fill_lever_form(page, profile)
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
