"""Verify the anonymous production demo and its real forwarding engine."""

import json
import time
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

LIVE_URL = "https://routeproof-lake.vercel.app"


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attributes = dict(attrs)
            if attributes.get("src"):
                self.sources.append(attributes["src"])


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def fetch(path, data=None):
    """Retry transient transport errors, without hiding application errors."""
    url = urljoin(LIVE_URL + "/", path)
    require(urlsplit(url).netloc == urlsplit(LIVE_URL).netloc, "Unexpected host")
    headers = {"User-Agent": "RouteProof-public-smoke/1.0"}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode("utf-8")
    request = Request(url, data=body, headers=headers)
    for attempt in range(3):
        started = time.monotonic()
        try:
            with urlopen(request, timeout=45) as response:
                require(
                    response.status == 200,
                    f"Unexpected HTTP {response.status} for {path}",
                )
                require(
                    urlsplit(response.url).netloc == urlsplit(LIVE_URL).netloc,
                    "Unexpected redirect",
                )
                payload = response.read(5 * 1024 * 1024 + 1)
                require(len(payload) <= 5 * 1024 * 1024, "Unexpected response size")
                print(f"200 {path} ({time.monotonic() - started:.2f}s)", flush=True)
                return payload, response.headers.get("Content-Type", "")
        except HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise
            print(f"Retry {path} after HTTP {error.code}", flush=True)
        except (URLError, TimeoutError) as error:
            if attempt == 2:
                raise
            print(f"Retry {path} after {type(error).__name__}", flush=True)
        time.sleep((3, 10)[attempt])


def get_json(path, data=None):
    payload, content_type = fetch(path, data)
    require("json" in content_type.lower(), f"Expected JSON at {path}")
    return json.loads(payload)


def verify():
    page, content_type = fetch("/")
    require(
        "text/html" in content_type and b"RouteProof" in page,
        "Dashboard is unavailable",
    )
    parser = Scripts()
    parser.feed(page.decode("utf-8"))
    assets = [source for source in parser.sources if source.startswith("/assets/")]
    require(assets, "Dashboard has no local JavaScript bundle")
    for source in assets:
        payload, content_type = fetch(source)
        require(
            "javascript" in content_type.lower() and payload,
            f"Invalid JavaScript bundle: {source}",
        )

    require(get_json("/api/health").get("status") == "ok", "API health failed")
    require(
        get_json("/api/capabilities").get("public_demo") is True,
        "Public mode is not isolated",
    )
    baseline = get_json("/api/examples/campus")
    candidate = get_json("/api/examples/backup-route-removed")
    gate = get_json(
        "/api/change-gate", {"before": baseline, "after": candidate, "max_faults": 2}
    )
    require(
        gate["decision"] == "BLOCK" and len(gate["scenarios"]) == 160,
        "Hidden redundancy failure was missed",
    )
    normal = gate["scenarios"][0]
    require(
        normal["before"]["passed"] == normal["after"]["passed"] == 7,
        "Unexpected normal-state result",
    )
    primary = next(
        (
            row
            for row in gate["scenarios"]
            if len(row["faults"]) == 1
            and row["faults"][0]["kind"] == "link"
            and row["faults"][0]["target"] == "Primary"
        ),
        None,
    )
    require(
        primary
        and primary["before"]["passed"] == 7
        and primary["after"]["passed"] == 3,
        "Primary failure results changed",
    )
    require(gate["corrections"], "Verified correction is missing")
    restored = get_json(
        "/api/change-gate",
        {
            "before": baseline,
            "after": gate["corrections"][0]["topology"],
            "max_faults": 2,
        },
    )
    require(
        restored["decision"] == "WARNING"
        and not any(row["blocking"] for row in restored["scenarios"]),
        "Correction no longer clears gate violations",
    )

    dependencies = get_json("/api/examples/service-dependency")
    report = get_json(
        "/api/topology/simulate",
        {"topology": dependencies, "failures": [{"kind": "dns", "target": "dns"}]},
    )
    require(
        len(report["report"]["regressions"]) == 4, "DNS dependency simulation failed"
    )
    print(
        "Anonymous dashboard, static bundle, API, 160-case gate, correction and dependency simulation passed."
    )


if __name__ == "__main__":
    verify()
