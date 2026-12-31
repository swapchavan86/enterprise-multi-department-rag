"""Upload sample_docs to a running local stack. Department comes from the file name prefix."""
import os
import sys
import time
from pathlib import Path

import requests

API = os.getenv("RAG_API_URL", "http://127.0.0.1:8000")
TOKEN = os.getenv("RAG_API_TOKEN", "local-development-token-change-before-sharing-000")
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def main() -> int:
    jobs = {}
    for path in sorted((Path(__file__).resolve().parents[1] / "sample_docs").glob("*.pdf")):
        response = requests.post(
            f"{API}/api/ingest", headers=HEADERS, timeout=120,
            files={"file": (path.name, path.read_bytes(), "application/pdf")},
            data={"department": path.name.split("_", 1)[0]},
        )
        response.raise_for_status()
        payload = response.json()
        print(f"{path.name}: {payload['status']}")
        if payload.get("job_id") and payload["status"] in {"queued", "processing", "retrying"}:
            jobs[payload["job_id"]] = path.name
    deadline = time.monotonic() + 180
    while jobs and time.monotonic() < deadline:
        time.sleep(3)
        for job_id, name in list(jobs.items()):
            status = requests.get(f"{API}/api/ingest/status/{job_id}", headers=HEADERS, timeout=30).json()
            if status.get("status") in {"completed", "failed", "skipped", "rejected"}:
                print(f"{name}: {status['status']}")
                if status["status"] != "completed":
                    return 1
                del jobs[job_id]
    if jobs:
        print("Timed out waiting for: " + ", ".join(jobs.values()))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
