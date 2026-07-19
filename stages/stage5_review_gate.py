import os
from datetime import datetime
from state.db import mark_link_processed

def append_to_review_log(url: str, platform: str, status: str, fill_result: dict):
    """Appends application attempt to a human-readable markdown log file."""
    os.makedirs('logs', exist_ok=True)
    log_path = 'logs/review_log.md'
    
    # Create file with header if it doesn't exist
    if not os.path.exists(log_path):
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write("# Job Application Review Log\n\n")
            f.write("| Date | Platform | URL | Status | Filled | Unfilled / Required Missing | Screenshot |\n")
            f.write("| --- | --- | --- | --- | --- | --- | --- |\n")
            
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    filled_str = ", ".join(fill_result.get("filled", [])) if fill_result.get("filled") else "None"
    
    unfilled = fill_result.get("unfilled", []) + fill_result.get("required_missing", [])
    unfilled_str = ", ".join(unfilled) if unfilled else "None"
    
    screenshot_link = f"[Screenshot]({fill_result.get('screenshot')})" if fill_result.get("screenshot") else "N/A"
    
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(f"| {date_str} | {platform} | [{url}]({url}) | **{status.upper()}** | {filled_str} | {unfilled_str} | {screenshot_link} |\n")

def run_review_gate(url: str, platform: str, fill_result: dict) -> str:
    """Displays filling summary to user in terminal and waits for review & submission action."""
    print("\n" + "="*60)
    print("                 HUMAN REVIEW GATE REQUIRED")
    print("="*60)
    print(f"Platform:      {platform.upper()}")
    print(f"Job URL:       {url}")
    print("-" * 60)
    
    if fill_result.get("success", False):
        print("[OK] Successfully Auto-Filled:")
        for field in fill_result.get("filled", []):
            print(f"    - {field}")
    else:
        print("[FAIL] Auto-fill was not performed or failed completely.")
        if "error" in fill_result:
            print(f"    Error: {fill_result['error']}")
            
    if fill_result.get("unfilled", []):
        print("[WARN] Unable to Auto-Fill (Optional/Other Fields):")
        for field in fill_result.get("unfilled", []):
            print(f"    - {field}")
            
    if fill_result.get("required_missing", []):
        print("[REQUIRED] REQUIRED Fields Missing (MUST fill manually):")
        for field in fill_result.get("required_missing", []):
            print(f"    - {field}")
            
    if fill_result.get("screenshot"):
        print(f"[SCREENSHOT] Review Screenshot: {fill_result['screenshot']}")
        
    print("-" * 60)
    print("Action needed: Please check the open browser window.")
    print("1. Complete any missing required fields or custom questions.")
    print("2. Submit the form manually.")
    print("3. Enter your action below to update application history:")
    print("-" * 60)
    
    while True:
        choice = input("Enter 's' to mark as SKIPPED, or press [Enter] once you have SUBMITTED the form: ").strip().lower()
        if choice == 's':
            status = 'skipped'
            print("Marked application as SKIPPED.")
            break
        elif choice == '':
            status = 'applied'
            print("Marked application as APPLIED.")
            break
        else:
            print("Invalid input. Please enter 's' or press [Enter] to submit.")
            
    # Mark in SQLite DB
    mark_link_processed(url, platform, status)
    
    # Append to markdown file log
    append_to_review_log(url, platform, status, fill_result)
    
    print("="*60 + "\n")
    return status

if __name__ == '__main__':
    # Test runner
    print("Testing Review Gate console output...")
    dummy_res = {
        "success": True,
        "filled": ["name", "email", "phone", "resume"],
        "unfilled": ["github"],
        "required_missing": ["Why do you want to join our company?", "Salary expectation"],
        "screenshot": "logs/screenshots/test_job.png"
    }
    status = run_review_gate(
        url="https://boards.greenhouse.io/acme/jobs/123456",
        platform="greenhouse",
        fill_result=dummy_res
    )
    print(f"Returned Status: {status}")
