import os
import base64
import json
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv

load_dotenv()

# If modifying these scopes, delete the file token.json.
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_gmail_service():
    """Authenticates and returns Gmail service API client."""
    creds = None
    # The file token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first time.
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Token refresh failed: {e}. Re-authenticating.")
                creds = None
        
        if not creds:
            if not os.path.exists('credentials.json'):
                raise FileNotFoundError(
                    "credentials.json not found!\n"
                    "To use the Gmail API stage, please download your OAuth client secrets JSON file\n"
                    "from the Google Cloud Console and save it as 'credentials.json' in the project root.\n"
                    "Instructions: https://developers.google.com/gmail/api/quickstart/python"
                )
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        
        # Save the credentials for the next run
        with open('token.json', 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)

def parse_parts(parts):
    """Recursively parses email body parts to extract text and html."""
    html_body = ""
    text_body = ""
    for part in parts:
        mime_type = part.get('mimeType')
        body = part.get('body', {})
        data = body.get('data')
        
        if data:
            decoded = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
            if mime_type == 'text/plain':
                text_body += decoded
            elif mime_type == 'text/html':
                html_body += decoded
        
        if 'parts' in part:
            h, t = parse_parts(part['parts'])
            html_body += h
            text_body += t
            
    return html_body, text_body

def fetch_email_content(service, message_id):
    """Fetches full content of an email message."""
    try:
        message = service.users().messages().get(userId='me', id=message_id, format='full').execute()
        payload = message.get('payload', {})
        headers = payload.get('headers', [])
        
        subject = ""
        date = ""
        sender = ""
        for header in headers:
            name = header.get('name', '').lower()
            if name == 'subject':
                subject = header.get('value', '')
            elif name == 'date':
                date = header.get('value', '')
            elif name == 'from':
                sender = header.get('value', '')

        html_body = ""
        text_body = ""
        
        # Body content can be in parts or direct body
        parts = payload.get('parts')
        if parts:
            html_body, text_body = parse_parts(parts)
        else:
            body = payload.get('body', {})
            data = body.get('data')
            if data:
                decoded = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                mime_type = payload.get('mimeType')
                if mime_type == 'text/plain':
                    text_body = decoded
                elif mime_type == 'text/html':
                    html_body = decoded

        # If html_body is empty, fallback to text_body for classification
        return {
            "id": message_id,
            "subject": subject,
            "date": date,
            "from": sender,
            "html_body": html_body if html_body else text_body,
            "text_body": text_body if text_body else html_body
        }
    except Exception as e:
        print(f"Error fetching message details for {message_id}: {e}")
        return None

def fetch_emails(limit=10):
    """Fetches recent emails based on Gmail sender and subject filter."""
    sender_filter = os.getenv("GMAIL_SENDER_FILTER", "placementoffice@vitbhopal.ac.in")
    subject_filter = os.getenv("GMAIL_SUBJECT_FILTER", "")
    
    mock_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'test_emails')
    
    def load_mocks():
        if os.path.exists(mock_dir):
            mock_files = [f for f in os.listdir(mock_dir) if f.endswith('.json') or f.endswith('.html')]
            if mock_files:
                print(f"Loading mock emails from {mock_dir}...")
                emails = []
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
                                "from": sender_filter,
                                "html_body": file.read(),
                                "text_body": "Mock content"
                            })
                return emails[:limit]
        return None

    # Check if credentials are set up; if not, immediately try mock fallback
    if not os.path.exists('credentials.json') and not os.path.exists('token.json'):
        mocks = load_mocks()
        if mocks is not None:
            print("Gmail credentials not found. Using offline mock mode.")
            return mocks
        raise FileNotFoundError(
            "credentials.json not found!\n"
            "Please create 'credentials.json' to authenticate with Gmail API, OR create a directory named 'test_emails' "
            "with raw email .html files or .json mock files for offline development."
        )

    # Try standard Gmail fetch
    try:
        service = get_gmail_service()
        query = f"from:{sender_filter}"
        if subject_filter:
            query += f" subject:({subject_filter})"
            
        print(f"Searching Gmail query: {query}")
        
        results = service.users().messages().list(userId='me', q=query, maxResults=limit).execute()
        messages = results.get('messages', [])
        
        emails = []
        for msg in messages:
            msg_id = msg['id']
            from state.db import is_email_processed
            if is_email_processed(msg_id):
                continue
                
            print(f"Fetching content for new email message ID: {msg_id}")
            email_data = fetch_email_content(service, msg_id)
            if email_data:
                emails.append(email_data)
                
        return emails
    except Exception as error:
        print(f"An error occurred fetching messages from Gmail API: {error}")
        mocks = load_mocks()
        if mocks is not None:
            print("Falling back to offline mock emails.")
            return mocks
        return []

if __name__ == '__main__':
    # Test runner
    try:
        emails = fetch_emails(limit=2)
        print(f"Successfully fetched {len(emails)} emails.")
        for idx, email in enumerate(emails):
            print(f"[{idx+1}] ID: {email['id']} | Subject: {email['subject']} | Date: {email['date']}")
    except Exception as e:
        print(f"Test run failed: {e}")
