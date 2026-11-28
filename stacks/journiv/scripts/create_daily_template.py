import os
import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://journiv.example.com"
JOURNAL_ID = os.environ["JOURNIV_JOURNAL_ID"]
EMAIL = os.environ["JOURNIV_EMAIL"]
PASSWORD = os.environ["JOURNIV_PASSWORD"]

TEMPLATE_TEXT = """Mood (1-10):
Sleep (hrs):
Energy:
Key event:
---
"""

def login(email, password):
    r = requests.post(f"{BASE_URL}/api/v1/auth/login",
                       json={"email": email, "password": password})
    r.raise_for_status()
    return r.json()["access_token"]

def create_templated_moment(token, journal_id):
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "entry": {
            "title": None,
            "content_delta": {"ops": [{"insert": TEMPLATE_TEXT}]},
            "journal_id": journal_id
        }
    }
    r = requests.post(f"{BASE_URL}/api/v1/moments", json=payload, headers=headers)
    r.raise_for_status()
    return r.json()

if __name__ == "__main__":
    token = login(EMAIL, PASSWORD)
    moment = create_templated_moment(token, JOURNAL_ID)
    print(f"Created moment {moment['id']} with templated entry")