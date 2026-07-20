import os
import time
from playwright.sync_api import Page

# Keyword maps for fuzzy matching Google Form questions
PROFILE_FIELD_KEYWORDS = {
    "name": ["name", "full name", "your name", "candidate name", "student name"],
    "email": ["email", "email address", "mail id"],
    "phone": ["phone", "mobile", "contact number", "whatsapp number"],
    "linkedin": ["linkedin"],
    "github": ["github"],
    "portfolio": ["portfolio", "website", "personal website", "blog"],
    "degree": ["degree", "branch", "specialization", "course", "stream"],
    "university": ["university", "college", "institute"],
    "graduation_date": ["graduation", "pass out year", "year of passing", "batch"],
}

def fill_google_form(page: Page, profile: dict) -> dict:
    """Fills a Google Form application using fuzzy label matching via Playwright."""
    filled_fields = []
    unfilled_fields = []
    required_missing = []
    
    # Wait for the form to load
    try:
        page.wait_for_selector("form", timeout=10000)
    except Exception as e:
        return {
            "success": False,
            "filled": [],
            "unfilled": [],
            "required_missing": [],
            "error": f"Google Form did not load in time: {e}"
        }
        
    time.sleep(1.5) # Soft delay for animations
    
    # Google Forms structure:
    # Each question is wrapped in a container, typically with class `.geS5ne` (or role="listitem")
    question_containers = page.locator("div[role='listitem'], div.geS5ne")
    container_count = question_containers.count()
    
    # If no standard containers, fall back to global inputs scan
    if container_count == 0:
        print("Standard question containers not found. Falling back to label-proximity scan.")
        # Fallback logic: scan all inputs
        inputs = page.locator("input[type='text'], input[type='email'], textarea")
        for i in range(inputs.count()):
            inp = inputs.nth(i)
            # Try to find some text nearby (placeholder, aria-label, etc)
            label_text = inp.get_attribute("aria-label") or inp.get_attribute("placeholder") or ""
            if not label_text:
                # Look at parent text
                label_text = inp.evaluate("el => el.parentElement ? el.parentElement.innerText : ''").strip()
            
            # Fuzzy match
            matched_field = None
            for field, keywords in PROFILE_FIELD_KEYWORDS.items():
                if any(kw in label_text.lower() for kw in keywords):
                    matched_field = field
                    break
                    
            if matched_field and profile.get(matched_field):
                val = str(profile.get(matched_field))
                try:
                    inp.fill(val)
                    filled_fields.append(matched_field)
                except Exception:
                    unfilled_fields.append(matched_field)
            else:
                # If required and empty
                is_req = inp.get_attribute("required") or inp.get_attribute("aria-required") == "true"
                if is_req and not inp.input_value():
                    required_missing.append(label_text or f"Input {i}")
                    
        return {
            "success": len(filled_fields) > 0,
            "filled": list(set(filled_fields)),
            "unfilled": list(set(unfilled_fields)),
            "required_missing": list(set(required_missing))
        }

    # Standard loop over geS5ne containers
    for idx in range(container_count):
        container = question_containers.nth(idx)
        
        # 1. Get the question label text
        # Usually inside role="heading" or class `.M7eMe`
        label_text = ""
        heading_el = container.locator("div[role='heading'], span.M7eMe, div.ah1Gse")
        if heading_el.count() > 0:
            label_text = heading_el.first.inner_text().strip()
        else:
            label_text = container.evaluate("el => el.innerText").split('\n')[0].strip()
            
        # Clean label (remove required asterisks)
        clean_label = label_text.replace("*", "").strip()
        
        # Check if this question is required
        is_required = (
            container.locator("span[aria-label='Required question']").count() > 0 or
            "*" in label_text or
            container.locator("[required]").count() > 0 or
            container.locator("[aria-required='true']").count() > 0
        )
        
        # 2. Match to a profile field
        matched_field = None
        for field, keywords in PROFILE_FIELD_KEYWORDS.items():
            if any(kw in clean_label.lower() for kw in keywords):
                matched_field = field
                break
                
        # 3. Locate input types inside this container
        text_inputs = container.locator("input[type='text'], input[type='email'], textarea")
        radio_options = container.locator("div[role='radio'], label")
        checkbox_options = container.locator("div[role='checkbox']")
        file_input = container.locator("input[type='file']")
        add_file_btn = container.locator("div[role='button']:has-text('Add file'), div[role='button']:has-text('Select file')")
        
        filled = False
        
        # Scenario A: Standard Text/Email Inputs
        if text_inputs.count() > 0:
            if matched_field and profile.get(matched_field):
                val = str(profile.get(matched_field))
                try:
                    text_inputs.first.fill(val)
                    filled_fields.append(matched_field)
                    filled = True
                except Exception as e:
                    print(f"Error filling text field '{clean_label}': {e}")
                    unfilled_fields.append(matched_field)
            
        # Scenario B: File Upload (Resume)
        elif file_input.count() > 0 or add_file_btn.count() > 0:
            resume_path = profile.get("resume_path")
            if resume_path and os.path.exists(resume_path):
                try:
                    if file_input.count() > 0:
                        file_input.first.set_input_files(resume_path)
                        filled_fields.append("resume")
                        filled = True
                    elif add_file_btn.count() > 0:
                        # Google Forms file uploads open a Google Drive picker dialog
                        # This requires Google Sign-in and standard iframe automation.
                        # We will flag it for manual action as it's login-walled and complex.
                        unfilled_fields.append("resume (file picker requires manual action)")
                except Exception as e:
                    print(f"Error uploading resume: {e}")
                    unfilled_fields.append("resume (upload failed)")
            else:
                unfilled_fields.append("resume (file not found)")
                
        # Scenario C: Radios or Checkboxes (Fuzzy Option Matching)
        elif (radio_options.count() > 0 or checkbox_options.count() > 0) and matched_field:
            val = str(profile.get(matched_field)).lower()
            # Try to match profile value with radio text
            options = radio_options if radio_options.count() > 0 else checkbox_options
            for opt_idx in range(options.count()):
                opt = options.nth(opt_idx)
                opt_text = opt.inner_text().strip().lower()
                if val == opt_text or val in opt_text:
                    try:
                        opt.click()
                        filled_fields.append(matched_field)
                        filled = True
                        break
                    except Exception:
                        pass
                        
        # 4. If required and we did not fill it, flag it
        if is_required and not filled:
            # Verify if it was already filled by other loops
            # Check if any input in it has a value
            has_val = False
            for ti_idx in range(text_inputs.count()):
                if text_inputs.nth(ti_idx).input_value().strip():
                    has_val = True
                    break
            if not has_val:
                required_missing.append(clean_label)
                
    return {
        "success": len(filled_fields) > 0,
        "filled": list(set(filled_fields)),
        "unfilled": list(set(unfilled_fields)),
        "required_missing": list(set(required_missing))
    }
