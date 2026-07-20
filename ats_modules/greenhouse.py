import os
import time
from playwright.sync_api import Page

def fill_greenhouse_form(page: Page, profile: dict) -> list:
    """Fills a Greenhouse job application form using Playwright."""
    filled_fields = []
    unfilled_fields = []

    # Helper function to try filling an input, logging success/failure
    def try_fill(selector, val, field_name):
        if not val:
            return False
        try:
            if page.locator(selector).count() > 0:
                page.locator(selector).first.fill(str(val))
                filled_fields.append(field_name)
                return True
        except Exception as e:
            print(f"Error filling {field_name} with selector {selector}: {e}")
        return False

    # Wait for the main body or application container to load
    page.wait_for_selector("form#application_form", timeout=10000)
    time.sleep(1) # Soft delay

    # 1. Handle Name (could be full name or split first/last)
    first_name_sel = "input[name='job_application[first_name]'], input#first_name"
    last_name_sel = "input[name='job_application[last_name]'], input#last_name"
    full_name_sel = "input[name='job_application[name]'], input#name"
    
    name_parts = profile.get("name", "").split(" ", 1)
    first_name = name_parts[0] if len(name_parts) > 0 else ""
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    if page.locator(first_name_sel).count() > 0 and page.locator(last_name_sel).count() > 0:
        try_fill(first_name_sel, first_name, "first_name")
        try_fill(last_name_sel, last_name, "last_name")
    elif page.locator(full_name_sel).count() > 0:
        try_fill(full_name_sel, profile.get("name"), "name")
    else:
        unfilled_fields.append("name")

    # 2. Email
    email_sel = "input[name='job_application[email]'], input#email"
    if not try_fill(email_sel, profile.get("email"), "email"):
        unfilled_fields.append("email")

    # 3. Phone
    phone_sel = "input[name='job_application[phone]'], input#phone"
    if not try_fill(phone_sel, profile.get("phone"), "phone"):
        unfilled_fields.append("phone")

    # 4. Resume upload
    resume_path = profile.get("resume_path")
    # In Greenhouse, resume input is typically file input
    # It might have name="job_application[resume]" or id="resume" or type="file" inside a button container
    resume_sel = "input[type='file'][name*='resume'], input[type='file']#resume_file, input[type='file']"
    if resume_path and os.path.exists(resume_path):
        try:
            if page.locator(resume_sel).count() > 0:
                # Get the first visible file input
                found = False
                for i in range(page.locator(resume_sel).count()):
                    el = page.locator(resume_sel).nth(i)
                    if el.is_visible():
                        el.set_input_files(resume_path)
                        filled_fields.append("resume")
                        found = True
                        break
                if not found:
                    # Fallback to setting on first element regardless
                    page.locator(resume_sel).first.set_input_files(resume_path)
                    filled_fields.append("resume")
            else:
                unfilled_fields.append("resume (file input selector not found)")
        except Exception as e:
            print(f"Error uploading resume: {e}")
            unfilled_fields.append("resume (upload failed)")
    else:
        unfilled_fields.append(f"resume (file not found at '{resume_path}')")

    # 5. LinkedIn
    linkedin_sel = "input[name*='linkedin'], input[name*='LinkedIn']"
    if profile.get("linkedin"):
        if not try_fill(linkedin_sel, profile.get("linkedin"), "linkedin"):
            unfilled_fields.append("linkedin")
    else:
        unfilled_fields.append("linkedin (not in profile)")

    # 6. GitHub
    github_sel = "input[name*='github'], input[name*='GitHub']"
    if profile.get("github"):
        if not try_fill(github_sel, profile.get("github"), "github"):
            unfilled_fields.append("github")

    # 7. Portfolio / Website
    portfolio_sel = "input[name*='portfolio'], input[name*='website'], input[name*='website_url']"
    if profile.get("portfolio"):
        try_fill(portfolio_sel, profile.get("portfolio"), "portfolio")

    # Custom inputs scan (for report generation)
    # We want to search for other text area questions or inputs that are required but unfilled
    required_missing = []
    try:
        # Standard greenhouse required class or attribute: aria-required="true" or has class "required" or asterisks
        inputs = page.locator("input[aria-required='true'], textarea[aria-required='true'], select[aria-required='true']")
        for i in range(inputs.count()):
            input_el = inputs.nth(i)
            # Check if value is empty
            val = input_el.input_value()
            if not val:
                # Find parent label text
                label_text = ""
                parent = input_el.first
                # Look upwards for label or text
                label_el = page.locator(f"label[for='{input_el.get_attribute('id')}']")
                if label_el.count() > 0:
                    label_text = label_el.first.inner_text().strip()
                else:
                    # Look for text context around parent
                    label_text = input_el.evaluate("el => el.parentElement.innerText").strip()
                
                # Clean up label text (strip newlines, asterisks, etc)
                label_text = label_text.replace("*", "").replace("\n", " ").strip()
                if label_text and len(label_text) < 100:
                    required_missing.append(label_text)
                else:
                    required_missing.append(input_el.get_attribute("name") or "Unnamed Required Field")
    except Exception as e:
        print(f"Error scanning required fields: {e}")

    # Remove duplicates from required_missing that we already filled
    # e.g., if Name was required and we filled it, it shouldn't show up here
    # but the locator check above uses `input_value()`, which already accounts for filled values! So it is correct.
    
    return {
        "success": len(filled_fields) > 0,
        "filled": filled_fields,
        "unfilled": unfilled_fields,
        "required_missing": required_missing
    }
