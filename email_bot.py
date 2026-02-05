import imaplib
import smtplib
import email
from email.header import decode_header
import os
from dotenv import load_dotenv
from openai import OpenAI
from email.message import EmailMessage   # <-- IMPORTANT FIX FOR UNICODE

# ------------------ STEP 1: LOAD CREDENTIALS (.env METHOD) ------------------

load_dotenv()

EMAIL = os.getenv("EMAIL")
APP_PASSWORD = os.getenv("APP_PASSWORD")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")  # may be None

if not EMAIL or not APP_PASSWORD:
    print("❌ ERROR: EMAIL or APP_PASSWORD missing in .env file.")
    exit()

# Initialize OpenAI client only if key exists
client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# ------------------ STEP 2: CONNECT TO GMAIL ------------------

def connect_to_email():
    mail = imaplib.IMAP4_SSL("imap.gmail.com")
    mail.login(EMAIL, APP_PASSWORD)
    return mail

# ------------------ STEP 3: READ UNREAD EMAILS ------------------

def read_emails(mail):
    mail.select("inbox")

    status, messages = mail.search(None, "UNSEEN")
    email_ids = messages[0].split()

    emails = []

    for e_id in email_ids[-5:]:
        _, msg_data = mail.fetch(e_id, "(RFC822)")
        for response_part in msg_data:
            if isinstance(response_part, tuple):
                msg = email.message_from_bytes(response_part[1])

                subject, encoding = decode_header(msg["Subject"])[0]
                if isinstance(subject, bytes):
                    subject = subject.decode()

                from_email = msg.get("From")

                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            body = part.get_payload(decode=True).decode(errors="ignore")
                            break
                else:
                    body = msg.get_payload(decode=True).decode(errors="ignore")

                emails.append({
                    "from": from_email,
                    "subject": subject,
                    "body": body
                })

    return emails

# ------------------ STEP 4: CLASSIFY EMAIL + DECIDE REPLY ------------------

def classify_email(subject, body):
    text = (subject + " " + body).lower()

    if "intern" in text or "internship" in text or "offer" in text:
        return "Internship", "Reply Mail"

    elif "urgent" in text or "important" in text:
        return "Important", "Reply Mail"

    elif "college" in text or "assignment" in text or "submission" in text:
        return "College", "Reply Mail"

    elif "promotion" in text or "offer" in text or "discount" in text:
        return "Promotions", "No-Reply Mail"

    elif "newsletter" in text or "update" in text:
        return "Newsletter", "No-Reply Mail"

    else:
        return "Others", "Reply Mail"

# ------------------ STEP 5A: OFFLINE FALLBACK REPLY ------------------

def offline_reply(subject, body):
    text = (subject + " " + body).lower()

    if "intern" in text or "internship" in text:
        reply_body = (
            "Hello,\n\n"
            "Thank you for your internship-related email. I appreciate this opportunity "
            "and confirm my interest. Please let me know the next steps.\n\n"
            "Best regards,\nYour Name"
        )

    elif "urgent" in text or "important" in text:
        reply_body = (
            "Hello,\n\n"
            "Thank you for marking this as urgent. I have received your message "
            "and will prioritize it accordingly.\n\n"
            "Best regards,\nYour Name"
        )

    elif "college" in text or "assignment" in text:
        reply_body = (
            "Hello,\n\n"
            "Thank you for the information regarding the college assignment. "
            "I will review it and take necessary action.\n\n"
            "Best regards,\nYour Name"
        )

    else:
        reply_body = (
            "Hello,\n\n"
            "Thank you for your email. I have received your message and will "
            "get back to you soon.\n\n"
            "Best regards,\nYour Name"
        )

    return f"""Subject: Re: {subject}

{reply_body}
"""

# ------------------ STEP 5B: AI REPLY WITH FALLBACK ------------------

def generate_ai_reply(subject, body):
    prompt = f"""
    Write a professional, specific, and meaningful reply to this email:

    Subject: {subject}
    Body: {body}

    Address the content directly. Be polite and clear.
    """

    try:
        if client is None:
            raise Exception("No API Key Provided")

        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a professional email assistant."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )

        reply_body = response.choices[0].message.content

        print("🤖 AI Reply Generated (OpenAI)")

        return f"""Subject: Re: {subject}

{reply_body}
"""

    except Exception as e:
        print("⚠️ OpenAI failed or quota exceeded. Using offline fallback reply.")
        print("Reason:", str(e))
        return offline_reply(subject, body)

# ------------------ STEP 6: SEND EMAIL (UTF-8 SAFE FIX) ------------------

def send_reply(to_email, subject, body):
    server = smtplib.SMTP_SSL("smtp.gmail.com", 465)
    server.login(EMAIL, APP_PASSWORD)

    ai_reply = generate_ai_reply(subject, body)

    # -------- PROFESSIONAL UTF-8 SAFE EMAIL --------
    msg = EmailMessage()
    msg["From"] = EMAIL
    msg["To"] = to_email
    msg["Subject"] = f"Re: {subject}"
    msg.set_content(ai_reply, subtype="plain", charset="utf-8")

    server.send_message(msg)   # <-- FIXES YOUR ERROR
    server.quit()

# ------------------ STEP 7: MAIN BOT LOGIC ------------------

def run_bot():
    print("Connecting to Gmail...")
    mail = connect_to_email()

    print("Reading unread emails...")
    emails = read_emails(mail)

    for e in emails:
        category, reply_status = classify_email(e["subject"], e["body"])

        print("\n--------------------------------")
        print("From:", e["from"])
        print("Subject:", e["subject"])
        print("Category:", category)
        print("Mail Type:", reply_status)

        sender = e["from"].split("<")[-1].replace(">", "")

        if reply_status == "Reply Mail":
            print("➡️ Generating reply (AI with fallback)...")
            send_reply(sender, e["subject"], e["body"])
            print("\n✅ Reply Sent Successfully!")

        else:
            print("⛔ No reply required for this category.")

print("\n======================================")
print("📨 EMAIL BOT STATUS: COMPLETED")
print("All unread emails have been processed.")
print("======================================")


# Run the bot
run_bot()
