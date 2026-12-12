"""Refresh public report click rankings from GA4, retaining old data on failure."""
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange, Dimension, Metric, RunReportRequest, Filter, FilterExpression,
)
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

ROOT = Path(__file__).resolve().parents[1]
START = os.environ.get("GA4_START_DATE", "2026-08-01")
END = "yesterday"

def slug(url):
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    if host not in {"redblood.win", "www.redblood.win", "open.substack.com", "redbloodmyblood.substack.com"}:
        return None
    if host == "open.substack.com" and not p.path.startswith("/pub/redbloodmyblood/"):
        return None
    if "/p/" not in p.path:
        return None
    return p.path.split("/p/", 1)[1].strip("/") or None

def main():
    archive = json.loads((ROOT / "reports.json").read_text(encoding="utf-8"))
    urls = {slug(r["url"]): r["url"] for r in archive if slug(r.get("url", ""))}
    credentials = Credentials.from_authorized_user_info(
        json.loads(os.environ["GA4_OAUTH_CREDENTIALS"]),
        scopes=["https://www.googleapis.com/auth/analytics.readonly"],
    )
    credentials.refresh(Request())
    client = BetaAnalyticsDataClient(credentials=credentials)
    counts = Counter()
    offset = 0
    while True:
        result = client.run_report(RunReportRequest(
            property="properties/" + os.environ["GA4_PROPERTY_ID"],
            date_ranges=[DateRange(start_date=START, end_date=END)],
            dimensions=[Dimension(name="linkUrl")],
            metrics=[Metric(name="eventCount")],
            dimension_filter=FilterExpression(and_group={"expressions": [
                FilterExpression(filter=Filter(field_name="eventName", string_filter={"value": "click", "match_type": "EXACT"})),
                FilterExpression(filter=Filter(field_name="hostName", string_filter={"value": "^(www\\.)?redbloodjournal\\.com$", "match_type": "FULL_REGEXP"})),
            ]}),
            limit=10000, offset=offset,
        ))
        if result.metadata.data_loss_from_other_row or result.metadata.subject_to_thresholding:
            raise RuntimeError("GA4 response is incomplete; preserving existing snapshot.")
        for row in result.rows:
            key = slug(row.dimension_values[0].value)
            if key in urls:
                counts[urls[key]] += int(row.metric_values[0].value)
        offset += len(result.rows)
        if offset >= result.row_count:
            break
        if not result.rows:
            raise RuntimeError("Incomplete pagination")
    if not counts:
        raise RuntimeError("No matching GA4 report clicks; preserving existing snapshot.")
    now = datetime.now(timezone.utc)
    data = {
        "label": "Most Clicked Reports",
        "period": f"{START} through yesterday (GA4 property time) • refreshed {now:%Y-%m-%d %H:%M UTC}",
        "source": "Google Analytics 4 outbound click events",
        "updated_at": now.isoformat(),
        "total_report_clicks": sum(counts.values()),
        "reports": [{"url": url, "clicks": n} for url, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))],
    }
    target = ROOT / "most-clicked.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(f"Updated {len(counts)} reports, {sum(counts.values())} clicks.")

if __name__ == "__main__":
    main()
