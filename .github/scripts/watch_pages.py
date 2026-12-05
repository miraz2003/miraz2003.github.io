"""Daily check of the official pages behind every upcoming deadline.

For each official URL it keeps a fingerprint of the lines that mention dates
(month names, years, dd/mm/yyyy, "deadline", "closing"). When that fingerprint
changes after the first check, the URL is listed in data.json under "changed"
so the website shows "page changed, check again" next to the deadline.
It never edits a date itself: dates are only changed after a person or Claude
reads the official page.
"""
import hashlib, html, json, re, sys, urllib.request, datetime, os

DATA = "data.json"
STATE = ".github/watch_state.json"
TODAY = datetime.date.today().isoformat()
UA = "Mozilla/5.0 (compatible; vlsi-guide-deadline-watch/1.0; +https://miraz2003.github.io)"
MONTHS = r"(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sep(t(ember)?)?|oct(ober)?|nov(ember)?|dec(ember)?)"
DATELINE = re.compile(r"(\b20(2[6-9])\b|\b\d{1,2}[./-]\d{1,2}[./-]20\d\d\b|\b" + MONTHS + r"\b.{0,12}\b\d{1,2}\b|\b\d{1,2}(st|nd|rd|th)?\s+" + MONTHS + r"\b|deadline|closing date|closes|apply by)", re.I)


def page_lines(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    raw = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h\d|td|th)>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    lines = [re.sub(r"\s+", " ", l).strip() for l in text.split("\n")]
    keep = sorted({l for l in lines if 6 < len(l) < 400 and DATELINE.search(l)})
    return keep


def reembed():
    """Keep the copy of the data inside index.html in step with data.json."""
    if not os.path.exists("index.html"):
        return
    page = open("index.html", encoding="utf-8").read()
    i = page.find("var EMBED = ")
    j = page.find(";\nfunction start(DATA)", i)
    if i < 0 or j < 0:
        return
    blob = open(DATA, encoding="utf-8").read().replace("</", "<\\/")
    open("index.html", "w", encoding="utf-8").write(page[: i + len("var EMBED = ")] + blob + page[j:])


def main():
    data = json.load(open(DATA, encoding="utf-8"))
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    changed = data.get("changed") or {}
    urls = sorted({x["url"] for x in data.get("dl", []) if x.get("url") and x.get("d", "") >= TODAY})
    checked = errors = newly = 0
    for url in urls:
        try:
            lines = page_lines(url)
        except Exception as e:  # blocked, timeout, 404: note it, never guess
            state.setdefault(url, {})["error"] = f"{TODAY}: {type(e).__name__}"
            errors += 1
            continue
        if not lines:
            continue
        fp = hashlib.sha256("\n".join(lines).encode()).hexdigest()
        old = state.get(url, {}).get("fp")
        if old and old != fp and url not in changed:
            changed[url] = {"d": TODAY}
            newly += 1
        state[url] = {"fp": fp, "seen": TODAY}
        checked += 1
    # forget changes for URLs no longer used by any upcoming deadline
    changed = {u: v for u, v in changed.items() if u in urls}
    if changed != (data.get("changed") or {}):
        data["changed"] = changed
        json.dump(data, open(DATA, "w", encoding="utf-8"), ensure_ascii=False)
        reembed()
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
    print(f"urls={len(urls)} checked={checked} unreachable={errors} newly_changed={newly} flagged_total={len(changed)}")


if __name__ == "__main__":
    sys.exit(main())
