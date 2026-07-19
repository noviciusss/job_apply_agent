import os
import argparse
import sys
import json
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from state.db import mark_email_processed, mark_link_processed, is_link_processed, get_link_status
from stages.stage1_fetch_mail import fetch_emails, fetch_email_content, get_gmail_service
from stages.stage2_extract_links import extract_and_classify_links
from stages.stage3_classify_ats import classify_ats
from stages.stage4_fill_form import fill_job_form
from stages.stage5_review_gate import run_review_gate, append_to_review_log

load_dotenv()

def run_pipeline(args):
    print("Initializing Job Application Pipeline...")
    
    # 1. Fetch emails
    try:
        if args.email_id:
            # Fetch specific email
            print(f"Fetching specific email ID: {args.email_id}...")
            service = get_gmail_service()
            email = fetch_email_content(service, args.email_id)
            emails = [email] if email else []
        elif args.mock:
            print("Forcing offline/mock mode...")
            mock_dir = os.path.join(os.path.dirname(__file__), 'test_emails')
            emails = []
            if os.path.exists(mock_dir):
                mock_files = [f for f in os.listdir(mock_dir) if f.endswith('.json') or f.endswith('.html')]
                for f in mock_files:
                    path = os.path.join(mock_dir, f)
                    if f.endswith('.json'):
                        with open(path, 'r', encoding='utf-8') as file:
                            emails.append(json.load(file))
                    else:
                        with open(path, 'r', encoding='utf-8') as file:
                            emails.append({
                                "id": f"mock_{f}",
                                "subject": f"Mock Email {f}",
                                "date": "Mon, 20 Jul 2026 00:00:00 +0000",
                                "from": "test@example.com",
                                "html_body": file.read(),
                                "text_body": "Mock content"
                            })
            if not emails:
                print("No mock emails found in 'test_emails/' directory.")
                return
        else:
            print("Fetching recent emails...")
            emails = fetch_emails(limit=args.limit)
    except Exception as e:
        print(f"Error fetching emails: {e}")
        print("Please check your credentials.json/token.json or 'test_emails/' setup.")
        sys.exit(1)
        
    if not emails:
        print("No new emails to process.")
        return
        
    print(f"Found {len(emails)} email(s) to process.")
    
    # Keep track of links processed in this session
    processed_count = 0
    
    for email in emails:
        print("\n" + "="*80)
        print(f"Processing Email: {email['subject']} (ID: {email['id']})")
        print("="*80)
        
        # 2. Extract and classify links (LLM stage)
        job_links = extract_and_classify_links(email['html_body'])
        
        if not job_links:
            print("No new job links found in this email.")
            mark_email_processed(email['id'])
            continue
            
        print(f"Found {len(job_links)} new job posting link(s) to process.")
        
        # Determine if we should spin up Playwright
        playable_links = []
        for url in job_links:
            # 3. Classify ATS
            ats_info = classify_ats(url)
            platform = ats_info["platform"]
            
            if platform in ["greenhouse", "lever"]:
                playable_links.append((url, platform))
            else:
                print(f"\n[!] Skipping auto-fill for {url} (Platform: {platform} is not supported in v1)")
                # For workday and custom, record as manual required
                mark_link_processed(url, platform, 'manual_required')
                append_to_review_log(url, platform, 'manual_required', {
                    "success": False,
                    "filled": [],
                    "unfilled": [],
                    "required_missing": ["ATS platform not supported in v1. Complete manually."],
                    "screenshot": None
                })
                processed_count += 1

        if not playable_links:
            print("No automatable (Greenhouse/Lever) job links to process in this email.")
            mark_email_processed(email['id'])
            continue

        if args.dry_run:
            print("\n[DRY RUN] Skipping Playwright execution and human review gate.")
            for url, platform in playable_links:
                print(f"  - Would automate: {url} ({platform})")
            # Don't mark email or link as processed on dry run so user can test again
            continue
            
        # 4. Open browser for forms
        print(f"\nLaunching browser to process {len(playable_links)} form(s)...")
        with sync_playwright() as p:
            # Headful browser is required so user can see and manually review/submit the form!
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            
            for url, platform in playable_links:
                print(f"\nProcessing Form: {url} ({platform})")
                page = context.new_page()
                
                try:
                    # Fill form (Stage 4)
                    fill_result = fill_job_form(page, url, platform)
                    
                    # Human Review Gate (Stage 5)
                    status = run_review_gate(url, platform, fill_result)
                    processed_count += 1
                except Exception as e:
                    print(f"\n[ERROR] Error automating form for {url}: {e}")
                    # Log failure in SQLite
                    mark_link_processed(url, platform, 'failed')
                    # Log failure in review log
                    append_to_review_log(url, platform, 'failed', {
                        "success": False,
                        "filled": [],
                        "unfilled": [],
                        "required_missing": [f"Automation error: {str(e)}"],
                        "screenshot": None
                    })
                finally:
                    page.close()
                    
            browser.close()
            
        # Done processing this email. Mark it as processed.
        mark_email_processed(email['id'])
        print(f"Finished processing email ID: {email['id']}.")

    print(f"\nPipeline run complete. Processed {processed_count} links.")

def run_isolated_stage(args):
    """Runs a single stage in isolation for testing and debugging."""
    stage = args.stage
    print(f"Running isolated Stage {stage}...")
    
    if stage == 1:
        emails = fetch_emails(limit=args.limit)
        print(f"Fetched {len(emails)} email(s).")
        for e in emails:
            print(f"- ID: {e['id']}, Subject: {e['subject']}")
            
    elif stage == 2:
        # Load sample HTML fixture
        sample_path = os.path.join('test_emails', 'sample_digest.html')
        if not os.path.exists(sample_path):
            print(f"Mock email fixture not found at {sample_path}. Please create it first.")
            return
        with open(sample_path, 'r', encoding='utf-8') as f:
            html = f.read()
        print(f"Extracting links from {sample_path}...")
        job_links = extract_and_classify_links(html)
        print(f"Done. Extracted Job Links: {job_links}")
        
    elif stage == 3:
        test_url = input("Enter a URL to classify: ").strip()
        if not test_url:
            test_url = "https://boards.greenhouse.io/acme/jobs/123456"
        res = classify_ats(test_url)
        print(f"Classification: {res}")
        
    elif stage == 4:
        test_url = input("Enter application form URL (Greenhouse/Lever): ").strip()
        if not test_url:
            test_url = "https://boards.greenhouse.io/acme/jobs/123456"
        platform = classify_ats(test_url)["platform"]
        print(f"Platform detected: {platform}")
        
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page()
            try:
                res = fill_job_form(page, test_url, platform)
                print(f"Form Fill Results:\n{json.dumps(res, indent=2)}")
                input("Press Enter to close browser...")
            finally:
                browser.close()
                
    elif stage == 5:
        test_url = "https://boards.greenhouse.io/acme/jobs/123456"
        platform = "greenhouse"
        dummy_res = {
            "success": True,
            "filled": ["name", "email", "phone", "resume"],
            "unfilled": ["github"],
            "required_missing": ["Salary expectation"],
            "screenshot": "logs/screenshots/test.png"
        }
        print("Running review gate with mock data...")
        status = run_review_gate(test_url, platform, dummy_res)
        print(f"Review Gate status returned: {status}")

def main():
    parser = argparse.ArgumentParser(description="Job Application Agent CLI Orchestrator")
    parser.add_argument("--dry-run", action="store_true", help="Runs fetch & classification stages but skips automation and review")
    parser.add_argument("--email-id", type=str, help="Process a single specific email message ID")
    parser.add_argument("--limit", type=int, default=5, help="Limit number of emails to fetch (default: 5)")
    parser.add_argument("--stage", type=int, choices=[1, 2, 3, 4, 5], help="Run a specific stage in isolation for testing")
    parser.add_argument("--mock", action="store_true", help="Force run pipeline in offline/mock mode using test_emails folder")
    
    args = parser.parse_args()
    
    if args.stage:
        run_isolated_stage(args)
    else:
        run_pipeline(args)

if __name__ == '__main__':
    main()
