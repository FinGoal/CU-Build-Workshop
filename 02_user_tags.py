"""Demo 2 — User tagging: /users/{id}/sync then read tags from /users/{id}.

Tagging runs in batches twice daily and only uses transactions from the last 90
days, so an empty tags list right after enrichment is normal.

    python 02_user_tags.py              # first uid in the CSV
    python 02_user_tags.py cu-demo-001  # a specific user
"""

import csv
import sys

import requests

from fingoal_client import auth_headers, get_access_token, get_config, print_header

CSV_PATH = "data/transactions.csv"
DEFAULT_USER_ID = "cu-demo-001"

def choose_user_id():
    if len(sys.argv) > 1:
        return sys.argv[1]
    try:
        with open(CSV_PATH, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if (row.get("uid") or "").strip():
                    return row["uid"].strip()
    except FileNotFoundError:
        pass
    return DEFAULT_USER_ID


def fetch_user(base_url, token, user_id):
    resp = requests.get(f"{base_url}/v3/users/{user_id}", headers=auth_headers(token))
    if resp.status_code == 401:
        raise SystemExit("Authentication failed (401). Check CLIENT_ID / CLIENT_SECRET in .env.")
    if resp.status_code == 404:
        raise SystemExit(f"User '{user_id}' not found (404). Enrich transactions for them first.")
    resp.raise_for_status()
    return resp.json()


def print_user(data):
    user = data.get("user", {})
    tags = user.get("tags") or []
    transactions = data.get("transactions", [])

    print_header(f"User {user.get('uid', '—')}")
    print(f"  tags             : {', '.join(tags) if tags else '(none yet)'}")
    print(f"  totaltransactions: {user.get('totaltransactions', '—')}")
    print(f"  lifetimeSavings  : {user.get('lifetimeSavings', '—')}")
    print(f"  registrationDate : {user.get('registrationDate', '—')}")

    print_header(f"Tagged transactions ({len(transactions)})")
    for txn in transactions:
        txn_tags = txn.get("tags") or []
        print(f"  • {txn.get('simple_description') or txn.get('original_description', '—')}"
              f"  [{txn.get('category', '—')}]  ${txn.get('amount', '—')}  {txn.get('date', '—')}")
        print(f"      tags: {', '.join(txn_tags) if txn_tags else '—'}")

    if not tags:
        print("\n  No user tags yet — expected right after enrichment. Tagging runs twice "
              "daily on\n  transactions from the last 90 days; re-run later to see tags appear.")


def main():
    base_url, client_id, client_secret, tenant_id = get_config()
    token = get_access_token(base_url, client_id, client_secret, tenant_id)
    if tenant_id:
        print(f"  tenant: {tenant_id}")
    user_id = choose_user_id()

    print_header(f"Triggering tag update (GET /v3/users/{user_id}/sync)")
    resp = requests.get(f"{base_url}/v3/users/{user_id}/sync", headers=auth_headers(token))
    print(f"  {resp.status_code}: {'sync triggered' if resp.status_code == 200 else resp.text}")

    print_header(f"Fetching tags (GET /v3/users/{user_id})")
    print_user(fetch_user(base_url, token, user_id))


if __name__ == "__main__":
    main()
