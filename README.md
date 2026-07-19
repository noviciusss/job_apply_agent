# Job Application Agent

An automated pipeline that fetches periodic job-digest emails, extracts application links, detects the ATS platform, pre-fills the form using Playwright, and pauses for manual human review and submission.

> [!IMPORTANT]
> **No unattended auto-submission:** The agent will NEVER click the final submit button. It fills the form, captures a screenshot, prints a review summary, and pauses. The user must manually review and click submit in the open browser window.

## Stack Overview
- **Mail fetch:** Gmail API (OAuth2) with offline mock fallback.
- **Link extraction & classification:** `BeautifulSoup` + `Groq API` (Llama 3.1 8B) with local rule-based fallback.
- **Form automation:** `Playwright` (headful mode).
- **State & Deduplication:** SQLite database.
- **Review Log:** Markdown file and terminal prompt.

---

## Getting Started

### 1. Installation

Install Python dependencies:
```bash
pip install -r requirements.txt
```

Install Playwright browsers:
```bash
playwright install chromium
```

### 2. Configuration

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` to configure your settings:
   - `GROQ_API_KEY`: Set your Groq API key (to run LLM classification). If left as the placeholder, the system will use rule-based heuristics fallback.
   - `GMAIL_SENDER_FILTER`: Defaults to `placementoffice@vitbhopal.ac.in`.
3. Configure `profile.json` with your application info (name, email, phone, social links, resume file path).
4. Put your resume PDF file in the location specified in `profile.json` (e.g. `assets/resume.pdf`).

---

## Authentication (Gmail API)

To authenticate with the Gmail API:
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project and enable the **Gmail API**.
3. Configure the OAuth Consent Screen (add yourself as a Test User and select the `gmail.readonly` scope).
4. Create **OAuth client ID credentials** (Application type: Desktop App).
5. Download the credentials JSON, rename it to `credentials.json`, and place it in the project root directory.
6. Run the script. A browser window will open asking you to log in and authorize the app. A `token.json` file will be created to preserve access for future runs.

### Offline/Mock Mode Fallback (No Google API Credentials needed)
If `credentials.json` is not present, the agent automatically checks for files in the `test_emails/` folder. It will load `test_emails/sample_digest.html` to simulate fetching an email, allowing you to run the entire pipeline immediately!

---

## Running the Agent

### Full Run
Run the full pipeline to process new emails, auto-fill forms, and enter review loops:
```bash
python main.py
```

### Dry Run (Recommended first time)
Fetch, extract, and classify links without launching Playwright or updating the processed links database:
```bash
python main.py --dry-run
```

### Run Isolated Stages
You can run any single stage in isolation to test or debug:
```bash
python main.py --stage <1-5>
```
- `--stage 1`: Fetch emails and print their IDs/subjects.
- `--stage 2`: Extract links from the local HTML mock file (`test_emails/sample_digest.html`) and run Groq/rule-based classification.
- `--stage 3`: Enter a prompt to classify a single URL's platform.
- `--stage 4`: Enter a URL to fill using Playwright.
- `--stage 5`: Run the review gate terminal prompt with dummy data.

---

## File Structure
- `main.py`: Top-level orchestrator and CLI entry point.
- `profile.json`: Source-of-truth configuration for personal information.
- `stages/`: Python scripts for each of the 5 pipeline stages.
- `ats_modules/`: Automated form fill implementations for Greenhouse and Lever.
- `state/`: Contains `db.py` and the SQLite database (`jobs.db`) tracking processed emails and links.
- `logs/`: Contains screenshot captures (`screenshots/*.png`) and the human-readable Markdown log (`review_log.md`).
- `test_emails/`: Mock HTML/JSON files for offline testing.
