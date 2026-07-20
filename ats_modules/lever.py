import os
import time
from playwright.sync_api import Page

def fill_lever_form(page: Page, profile: dict) -> list:
    """Fills a Lever job application form using Playwright."""
    filled_fields = []
    unfilled_fields = []

    # Helper function to try filling an input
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

    # Wait for Lever's application page to load (it usually has standard form input fields)
    page.wait_for_selector("input[name='name']", timeout=10000)
    time.sleep(1) # Soft delay

    # 1. Full Name
    if not try_fill("input[name='name']", profile.get("name"), "name"):
        unfilled_fields.append("name")

    # 2. Email
    if not try_fill("input[name='email']", profile.get("email"), "email"):
        unfilled_fields.append("email")

    # 3. Phone
    if not try_fill("input[name='phone']", profile.get("phone"), "phone"):
        unfilled_fields.append("phone")

    # 4. Resume upload
    resume_path = profile.get("resume_path")
    resume_sel = "input[type='file']#resume-upload-input, input[type='file']"
    if resume_path and os.path.exists(resume_path):
        try:
            if page.locator(resume_sel).count() > 0:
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
    linkedin_sel = "input[name='urls[LinkedIn]'], input[placeholder*='LinkedIn'], input[name*='linkedin']"
    if profile.get("linkedin"):
        if not try_fill(linkedin_sel, profile.get("linkedin"), "linkedin"):
            unfilled_fields.append("linkedin")
    else:
        unfilled_fields.append("linkedin (not in profile)")

    # 6. GitHub
    github_sel = "input[name='urls[GitHub]'], input[placeholder*='GitHub'], input[name*='github']"
    if profile.get("github"):
        try_fill(github_sel, profile.get("github"), "github")

    # 7. Portfolio / Website
    portfolio_sel = "input[name='urls[Portfolio]'], input[name='urls[Other]'], input[placeholder*='portfolio'], input[placeholder*='Website']"
    if profile.get("portfolio"):
        try_fill(portfolio_sel, profile.get("portfolio"), "portfolio")

    # Scan for required fields that are empty (custom questions)
    required_missing = []
    try:
        # Lever fields are grouped inside divs with class 'application-question'
        # Required ones usually have a span/element indicating they are required
        # or have the `required` attribute.
        inputs = page.locator("input[required], textarea[required], select[required]")
        for i in range(inputs.count()):
            input_el = inputs.nth(i)
            # Check if value is empty
            val = input_el.input_value()
            if not val:
                # Let's find label or context text
                # Often it's the text in the parent or siblings
                label_text = input_el.evaluate("""el => {
                    let parent = el.closest('.application-question');
                    if (parent) {
                        let label = parent.querySelector('.application-label');
                        return label ? label.innerText : parent.innerText;
                    }
                    return el.name || 'Unnamed Required Field';
                }""")
                # Clean up text
                label_text = label_text.replace("*", "").replace("\n", " ").strip()
                if label_text and len(label_text) < 100:
                    required_missing.append(label_text)
                else:
                    required_missing.append(input_el.get_attribute("name") or "Unnamed Required Field")
    except Exception as e:
        print(f"Error scanning required fields: {e}")

    return {
        "success": len(filled_fields) > 0,
        "filled": filled_fields,
        "unfilled": unfilled_fields,
        "required_missing": required_missing
    }
