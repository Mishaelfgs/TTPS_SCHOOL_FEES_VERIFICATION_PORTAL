import os
import re
import base64
from datetime import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from sqlalchemy.orm import Session
from app.models import Payment, PaymentStatusEnum, Student, SchoolClass

# If modifying these scopes, delete the file token.json.
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_gmail_service():
    """Authenticates and returns the Gmail API service instance."""
    creds = None
    # token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first time.
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists('credentials.json'):
                raise FileNotFoundError(
                    "Missing 'credentials.json' from Google Cloud Console! "
                    "Download your OAuth client credentials and place them in the project root."
                )
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        
        # Save the credentials for the next run
        with open('token.json', 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)


def verify_pending_payments_via_gmail(db: Session):
    """
    Scans the Gmail inbox for bank credit alerts, parses amount and reference,
    and automatically verifies matching PENDING payments in the SQLite database.
    """
    try:
        service = get_gmail_service()
        
        # Search for recent messages in the inbox (e.g., looking for credit alerts or bank keywords)
        results = service.users().messages().list(userId='me', q='is:unread (CR OR Credit OR Alert OR Transfer)', maxResults=20).execute()
        messages = results.get('messages', [])

        if not messages:
            return {"matched_count": 0, "message": "No new bank alert emails found."}

        matched_count = 0

        for msg_info in messages:
            msg = service.users().messages().get(userId='me', id=msg_info['id'], format='full').execute()
            
            # Extract email body snippet or payload data
            payload = msg.get('payload', {})
            body_data = ""
            
            if 'parts' in payload:
                for part in payload['parts']:
                    if part.get('mimeType') == 'text/plain':
                        data = part.get('body', {}).get('data', '')
                        if data:
                            body_data = base64.urlsafe_b64decode(data.encode('UTF-8')).decode('utf-8', errors='ignore')
            elif 'body' in payload:
                data = payload['body'].get('data', '')
                if data:
                    body_data = base64.urlsafe_b64decode(data.encode('UTF-8')).decode('utf-8', errors='ignore')

            if not body_data:
                body_data = msg.get('snippet', '')

            # --- REGEX PARSING FOR BANK ALERTS ---
            # Looks for amounts like NGN 75,000.00 or 75000 and reference codes like GTB-REF-... or NIBSS IDs
            # Example search patterns
            amount_match = re.search(r'(?:NGN|N)?\s*([\d,]+\.\d{2})', body_data)
            ref_match = re.search(r'(?:Ref|Session ID|Trf Ref)[:\s-]*([A-Za-z0-9\-]{6,})', body_data, re.IGNORECASE)

            if amount_match and ref_match:
                parsed_amount_str = amount_match.group(1).replace(',', '')
                try:
                    parsed_amount = float(parsed_amount_str)
                except ValueError:
                    continue
                
                parsed_ref = ref_match.group(1).strip()

                # Check if there is a PENDING payment matching this reference and amount
                pending_payment = db.query(Payment).filter(
                    Payment.status == PaymentStatusEnum.PENDING,
                    Payment.bank_reference.ilike(f"%{parsed_ref}%")
                ).first()

                if pending_payment and abs(float(pending_payment.amount_paid) - parsed_amount) < 1.0:
                    # MATCH FOUND! Automatically verify payment
                    pending_payment.status = PaymentStatusEnum.VERIFIED
                    pending_payment.receipt_number = f"TTPS-RCP-{int(datetime.utcnow().timestamp())}"
                    pending_payment.admin_notes = "Verified automatically via Bank Gmail API integration."
                    db.commit()
                    
                    # Mark email as read so it isn't parsed twice
                    service.users().messages().batchModify(
                        userId='me',
                        body={'ids': [msg_info['id']], 'removeLabelIds': ['UNREAD']}
                    ).execute()
                    
                    matched_count += 1

        return {"matched_count": matched_count, "message": f"Successfully reconciled {matched_count} payments via bank emails."}

    except Exception as e:
        print(f"Gmail API background check error: {e}")
        return {"matched_count": 0, "error": str(e)}