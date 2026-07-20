from urllib.parse import urlparse

def classify_ats(url: str) -> dict:
    """Classifies a URL into its corresponding ATS platform based on the domain/path."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    
    # Check Greenhouse
    if 'greenhouse.io' in domain:
        return {"url": url, "platform": "greenhouse"}
        
    # Check Lever
    if 'lever.co' in domain:
        return {"url": url, "platform": "lever"}
        
    # Check Google Forms
    if 'forms.gle' in domain or 'docs.google.com' in domain and '/forms' in parsed.path:
        return {"url": url, "platform": "google_form"}
        
    # Check Workday
    if 'myworkdayjobs.com' in domain:
        return {"url": url, "platform": "workday"}
        
    # Fallback to custom
    return {"url": url, "platform": "custom"}

if __name__ == '__main__':
    # Test cases
    test_urls = [
        "https://boards.greenhouse.io/acme/jobs/123456",
        "https://job-boards.greenhouse.io/acme/jobs/123456",
        "https://jobs.lever.co/starkindustries/789-abc",
        "https://wayne.myworkdayjobs.com/en-US/WayneCareers/job/R998",
        "https://randomstartup.com/careers/apply"
    ]
    
    print("Testing ATS Classification:")
    for url in test_urls:
        result = classify_ats(url)
        print(f"URL: {result['url']} -> Platform: {result['platform']}")
