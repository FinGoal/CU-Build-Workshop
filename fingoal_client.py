"""Shared helpers for the FinGoal Insights API demos: config, auth, CSV, printing."""

import csv
import os
from datetime import datetime

import requests
from dotenv import load_dotenv

DEFAULT_BASE_URL = "https://findmoney-dev.fingoal.com"

VALID_ACCOUNT_TYPES = {
    "checking", "savings", "creditCard", "businessChecking", "businessSavings",
    "businessCreditCard", "businessLoan", "loan", "investments",
}
VALID_SETTLEMENTS = {"debit", "credit"}
REQUIRED_COLUMNS = [
    "uid", "amountnum", "date", "original_description",
    "transactionid", "accountType", "settlement",
]


def get_config():
    """Load config from .env; exit if client creds missing. tenant_id is optional."""
    load_dotenv()
    base_url = os.getenv("BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    client_id = os.getenv("CLIENT_ID")
    client_secret = os.getenv("CLIENT_SECRET")
    tenant_id = (os.getenv("TENANT_ID") or "").strip() or None
    if not client_id or not client_secret:
        raise SystemExit("Copy .env.example to .env and set CLIENT_ID and CLIENT_SECRET.")
    return base_url, client_id, client_secret, tenant_id


def get_access_token(base_url, client_id, client_secret, tenant_id=None):
    """Exchange credentials for a JWT. Pass tenant_id to scope the token to a tenant."""
    body = {"client_id": client_id, "client_secret": client_secret}
    if tenant_id:
        body["tenant_id"] = tenant_id
    resp = requests.post(f"{base_url}/v3/authentication", json=body)
    if resp.status_code == 401:
        raise SystemExit("Authentication failed (401). Check CLIENT_ID / CLIENT_SECRET in .env.")
    resp.raise_for_status()
    return resp.json()["access_token"]


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def load_transactions_from_csv(path):
    """Read the CSV into API-ready transaction dicts, skipping invalid rows with a warning."""
    transactions = []
    with open(path, newline="", encoding="utf-8") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            problem = _validate_row(row)
            if problem:
                print(f"  [skip] row {line_no}: {problem}")
                continue
            txn = {c: row[c].strip() for c in REQUIRED_COLUMNS}
            txn["amountnum"] = float(txn["amountnum"])
            accountid = (row.get("accountid") or "").strip()
            if accountid:
                txn["accountid"] = accountid
            transactions.append(txn)
    return transactions


def _validate_row(row):
    """Return why the row is invalid, or None if it's fine."""
    for col in REQUIRED_COLUMNS:
        if not (row.get(col) or "").strip():
            return f"missing '{col}'"
    amount = row["amountnum"].strip()
    try:
        float(amount)
    except ValueError:
        return f"amountnum '{amount}' is not a number"
    if len(amount) >= 11:
        return f"amountnum '{amount}' too long (< 11 chars)"
    if not 3 <= len(row["original_description"].strip()) <= 198:
        return "original_description must be 3-198 chars"
    if row["settlement"].strip() not in VALID_SETTLEMENTS:
        return "settlement must be 'debit' or 'credit'"
    if row["accountType"].strip() not in VALID_ACCOUNT_TYPES:
        return f"unsupported accountType '{row['accountType'].strip()}'"
    try:
        datetime.strptime(row["date"].strip(), "%Y-%m-%d")
    except ValueError:
        return f"date '{row['date'].strip()}' must be YYYY-MM-DD"
    return None


def to_base_payload(txn):
    """Copy without accountid — the /cleanup/base schema rejects it."""
    return {k: v for k, v in txn.items() if k != "accountid"}


def print_header(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def _first(txn, *keys):
    for key in keys:
        value = txn.get(key)
        if value not in (None, "", [], {}):
            return value
    return "—"


def print_enriched_txn(txn):
    tags = txn.get("transactionTags") or []
    location = ", ".join(p for p in (txn.get("merchantCity"), txn.get("merchantState")) if p)
    category = _first(txn, "category")
    if txn.get("categoryId") not in (None, ""):
        category = f"{category} (id {txn['categoryId']})"
    print(f"  • {_first(txn, 'merchantName')}")
    print(f"      txn        : {txn.get('transactionid', '—')}  (uid {txn.get('uid', '—')})")
    print(f"      amount     : ${txn.get('amountnum', '—')}")
    print(f"      description: {_first(txn, 'simpleDescription', 'simple_description')}")
    print(f"      category   : {category}")
    print(f"      tags       : {', '.join(tags) if tags else '—'}")
    print(f"      location   : {location or '—'}")
    print(f"      website    : {_first(txn, 'website', 'merchantLogoURL')}")


def print_failed_txn(txn):
    print(f"  ✗ {txn.get('transactionid', '—')} (uid {txn.get('uid', '—')}): "
          f"{txn.get('error_message', 'unknown error')}")
