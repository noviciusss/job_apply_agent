import os
import re
import json
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from groq import Groq
from state.db import is_link_processed

load_dotenv()

# Common non-job domains and patterns to filter out before LLM pass
JUNK_DOMAINS = [
    'linkedin.com/school', 'linkedin.com/company', 'twitter.com', 'facebook.com', 
    'instagram.com', 'youtube.com', 'vitbhopal.ac.in', 'google.com/maps', 
    'github.com/vitbhopal', 'unsubscribe'
]

def clean_url(url: str) -> str:
    """Cleans up query parameters from URLs (e.g., tracking tags)."""
    parsed = urlparse(url)
    # Keep essential query params for greenhouse/lever if they exist, but strip tracking
    # For simplicity, we just rebuild the URL without tracking params if they match common ones
    query_parts = []
    if parsed.query:
        for param in parsed.query.split('&'):
            if not any(track in param.lower() for track in ['utm_', 'source', 'medium', 'campaign']):
                query_parts.append(param)
    
    query = '&'.join(query_parts)
    return parsed._replace(query=query).geturl()

def extract_candidate_links(html_body: str) -> list:
    """Parses HTML and extracts links with their anchor text and surrounding context."""
    soup = BeautifulSoup(html_body, 'html.parser')
    candidates = []
    
    # Extract all links
    for link in soup.find_all('a', href=True):
        url = link['href'].strip()
        
        # Skip empty, mailto, javascript, or tel links
        if not url.startswith('http'):
            continue
            
        # Strip tracking query params
        url = clean_url(url)
        
        # Pre-filter junk domains
        if any(junk in url.lower() for junk in JUNK_DOMAINS):
            continue
            
        anchor_text = link.get_text(strip=True)
        # Find some context (parent element text or surrounding sibling text)
        parent = link.find_parent()
        context = ""
        if parent:
            context = parent.get_text(strip=True)
            # Limit context length
            if len(context) > 200:
                context = context[:200] + "..."
                
        # Skip duplicate links within the same email
        if not any(c['url'] == url for c in candidates):
            candidates.append({
                "url": url,
                "anchor_text": anchor_text,
                "context": context
            })
            
    return candidates

def classify_links_with_rules(candidates: list) -> list:
    """Rule-based classification fallback when LLM is unavailable."""
    classified = []
    for c in candidates:
        url_lower = c['url'].lower()
        anchor_lower = c['anchor_text'].lower()
        context_lower = c['context'].lower()
        
        is_job = False
        
        # Look for typical ATS/careers indicators
        if any(ats in url_lower for ats in ['greenhouse.io', 'lever.co', 'myworkdayjobs.com']):
            is_job = True
        elif any(kw in url_lower for kw in ['/job', '/career', '/apply', '/position']):
            is_job = True
        elif any(kw in anchor_lower or kw in context_lower for kw in ['apply', 'job', 'position', 'intern', 'role', 'engineer']):
            if not any(junk in url_lower for junk in ['login', 'signin', 'register', 'home', 'about', 'contact']):
                is_job = True
                
        classified.append({
            "url": c['url'],
            "is_job_posting": is_job,
            "reason": "Rule-based heuristics match"
        })
    return classified

def classify_links_with_groq(candidates: list) -> list:
    """Classifies candidate links using Groq API in a single batch."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "gsk_placeholder_key_edit_me":
        print("Using rule-based classification fallback (no valid GROQ_API_KEY configured).")
        return classify_links_with_rules(candidates)
        
    client = Groq(api_key=api_key)
    
    # We serialize candidates for the LLM
    items_to_classify = [
        {
            "index": idx,
            "url": c['url'],
            "anchor_text": c['anchor_text'],
            "context": c['context']
        }
        for idx, c in enumerate(candidates)
    ]
    
    prompt = f"""You are an assistant that classifies links from college placement/job digest emails.
Your task is to identify which links are direct application forms or job description pages for specific job roles (like Greenhouse, Lever, Workday, or custom career site pages where a student can apply for a position).
Exclude: homepages, general college links, unsubscribe links, student login portals, company general websites, social media links.

Analyze the following list of links:
{json.dumps(items_to_classify, indent=2)}

Respond with a JSON object containing a "classifications" array, where each item has:
- "index": the index of the link from the input
- "is_job_posting": boolean (true if it's a specific job posting/application page, false otherwise)
- "reason": a short explanation of your classification

Example response:
{{
  "classifications": [
    {{ "index": 0, "is_job_posting": true, "reason": "Greenhouse application link for a Software Engineer role" }},
    {{ "index": 1, "is_job_posting": false, "reason": "Unsubscribe link" }}
  ]
}}
"""

    try:
        chat_completion = client.chat.completions.create(
            messages=[
                {"role": "system", "content": "You are a professional assistant that outputs strict JSON."},
                {"role": "user", "content": prompt}
            ],
            model="llama-3.1-8b-instant",
            response_format={"type": "json_object"},
            temperature=0.0
        )
        
        response_content = chat_completion.choices[0].message.content
        result = json.loads(response_content)
        classifications = result.get("classifications", [])
        
        # Map classification results back to candidate objects
        classified = []
        class_map = {item['index']: item for item in classifications}
        
        for idx, c in enumerate(candidates):
            cls_info = class_map.get(idx, {"is_job_posting": False, "reason": "No response from LLM"})
            classified.append({
                "url": c['url'],
                "is_job_posting": cls_info.get("is_job_posting", False),
                "reason": cls_info.get("reason", "")
            })
            
        return classified
        
    except Exception as e:
        print(f"Error calling Groq API: {e}. Falling back to rule-based classification.")
        return classify_links_with_rules(candidates)

def extract_and_classify_links(html_body: str) -> list:
    """Full workflow: extracts links, filters processed ones, classifies remaining, and returns job links."""
    candidates = extract_candidate_links(html_body)
    if not candidates:
        return []
        
    # Filter out links that have already been processed in SQLite
    new_candidates = [c for c in candidates if not is_link_processed(c['url'])]
    
    if not new_candidates:
        print("All extracted links have already been processed.")
        return []
        
    print(f"Extracted {len(candidates)} candidate links, {len(new_candidates)} are new. Classifying...")
    
    classifications = classify_links_with_groq(new_candidates)
    
    job_links = []
    for cls in classifications:
        if cls['is_job_posting']:
            job_links.append(cls['url'])
            print(f"  [+] Job Link: {cls['url']} (Reason: {cls['reason']})")
        else:
            print(f"  [-] Skip Link: {cls['url']} (Reason: {cls['reason']})")
            # We can also store skipped links in DB to avoid classifying them again
            from state.db import mark_link_processed
            mark_link_processed(cls['url'], 'unknown', 'skipped')
            
    return job_links

if __name__ == '__main__':
    # Test runner
    sample_html = """
    <html>
        <body>
            <p>Apply for <a href="https://boards.greenhouse.io/acme/jobs/123">Software Engineer</a> at Acme.</p>
            <p>Apply for <a href="https://jobs.lever.co/levercompany/456">Product Manager</a> at LeverCompany.</p>
            <p>Unsubscribe <a href="https://vitbhopal.ac.in/unsub">here</a>.</p>
        </body>
    </html>
    """
    print("Testing extraction and classification on sample HTML...")
    job_urls = extract_and_classify_links(sample_html)
    print("Detected Job URLs:", job_urls)
