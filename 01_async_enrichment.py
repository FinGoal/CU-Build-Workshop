"""Demo 1 — Async enrichment: submit to /cleanup/base, poll /cleanup/{id} for results.

    python 01_async_enrichment.py              # submit the CSV and poll
    python 01_async_enrichment.py <batch_id>   # re-poll an existing batch
"""

import sys
import time

import requests

from fingoal_client import (
    auth_headers, get_access_token, get_config, load_transactions_from_csv,
    print_enriched_txn, print_failed_txn, print_header, to_base_payload,
)

CSV_PATH = "data/transactions.csv"
POLL_INTERVAL_SECONDS = 3
MAX_POLL_ATTEMPTS = 10


def submit_batch(base_url, token, transactions):
    """POST transactions to /cleanup/base, return the batch_request_id."""
    payload = [to_base_payload(t) for t in transactions]
    resp = requests.post(
        f"{base_url}/v3/cleanup/base",
        json={"transactions": payload},
        headers=auth_headers(token),
    )
    if resp.status_code == 401:
        raise SystemExit("Authentication failed (401). Check CLIENT_ID / CLIENT_SECRET in .env.")
    if resp.status_code == 400:
        raise SystemExit(f"Validation failed (400):\n{resp.text}")
    resp.raise_for_status()

    data = resp.json()
    print(f"  received={data.get('transactions_received')} "
          f"validated={data.get('transactions_validated')} "
          f"processing={data.get('processing')}")
    batch_id = data.get("batch_request_id") or data.get("status", {}).get("batch_request_id")
    if not batch_id:
        raise SystemExit(f"No batch_request_id in response:\n{resp.text}")
    return batch_id


def poll_for_results(base_url, token, batch_id):
    """Poll /cleanup/{id} until results appear. In production a webhook replaces this."""
    url = f"{base_url}/v3/cleanup/{batch_id}"
    for attempt in range(1, MAX_POLL_ATTEMPTS + 1):
        resp = requests.get(url, headers=auth_headers(token))
        if resp.status_code == 401:
            raise SystemExit("Authentication failed (401). Check CLIENT_ID / CLIENT_SECRET in .env.")
        if resp.status_code == 200:
            data = resp.json()
            enriched = data.get("enrichedTransactions", [])
            failed = data.get("failedTransactions", [])
            if enriched or failed:
                print(f"  attempt {attempt}/{MAX_POLL_ATTEMPTS}: ready")
                return enriched, failed
            print(f"  attempt {attempt}/{MAX_POLL_ATTEMPTS}: processing...")
        elif resp.status_code == 404:
            print(f"  attempt {attempt}/{MAX_POLL_ATTEMPTS}: not ready (404)...")
        else:
            print(f"  attempt {attempt}/{MAX_POLL_ATTEMPTS}: {resp.status_code} {resp.text}")
        if attempt < MAX_POLL_ATTEMPTS:
            time.sleep(POLL_INTERVAL_SECONDS)
    return None, None


def main():
    base_url, client_id, client_secret, tenant_id = get_config()
    token = get_access_token(base_url, client_id, client_secret, tenant_id)
    if tenant_id:
        print(f"  tenant: {tenant_id}")

    if len(sys.argv) > 1:
        batch_id = sys.argv[1]
    else:
        print_header("Submitting transactions (POST /v3/cleanup/base)")
        transactions = load_transactions_from_csv(CSV_PATH)
        if not transactions:
            raise SystemExit(f"No valid transactions in {CSV_PATH}.")
        print(f"  loaded {len(transactions)} transaction(s)")
        batch_id = submit_batch(base_url, token, transactions)
        print(f"  batch_request_id: {batch_id}")

    print_header(f"Polling for results (GET /v3/cleanup/{batch_id})")
    enriched, failed = poll_for_results(base_url, token, batch_id)
    if enriched is None:
        raise SystemExit(
            f"\nStill processing after ~{POLL_INTERVAL_SECONDS * MAX_POLL_ATTEMPTS}s. "
            f"Re-run to re-poll:\n    python 01_async_enrichment.py {batch_id}"
        )

    print_header(f"Results ({len(enriched)} enriched, {len(failed)} failed)")
    for txn in enriched:
        print_enriched_txn(txn)
    for txn in failed:
        print_failed_txn(txn)


if __name__ == "__main__":
    main()
