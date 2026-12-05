"""Tolerant Reuters SGML parser, keeping every article including BRIEF and UNPROC."""

import argparse, html, json, re, zipfile
from datetime import datetime
from pathlib import Path
from collections import Counter

BLOCK = re.compile(r"<REUTERS\b([^>]*)>(.*?)</REUTERS\s*>", re.I | re.S)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def clean(s):
    s = re.sub(r"&#(?:0?[0-9]|[12][0-9]|3[01]);", "", s)
    return " ".join(CONTROL.sub("", html.unescape(s)).split())


def raw_field(s, tag):
    m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}\s*>", s, re.I | re.S)
    return m.group(1) if m else ""


def field(s, tag):
    return clean(raw_field(s, tag))


def labels(s, tag):
    return [
        clean(x) for x in re.findall(r"<D>(.*?)</D>", raw_field(s, tag), re.S | re.I)
    ]


def article(attrs, s):
    id_ = re.search(r'\bNEWID="(\d+)"', attrs).group(1)
    raw_date = field(s, "DATE")
    date_source = "publication"
    try:
        date = datetime.strptime(
            raw_date.split(".")[0], "%d-%b-%Y %H:%M:%S"
        ).isoformat()
    except ValueError:
        date = datetime.strptime(raw_date.split()[0], "%d-%b-%Y").isoformat()
        date_source = "publication_day_only"  # malformed time; preserve the known day
    title, body, dateline = (field(s, t) for t in ("TITLE", "BODY", "DATELINE"))
    text = raw_field(s, "TEXT")
    if not body and re.search(r'<TEXT\b[^>]*TYPE="UNPROC"', s, re.I):
        body = clean(re.sub(r"<[^>]+>", " ", text))
    byline = re.sub(r"^By\s+", "", field(s, "AUTHOR"), flags=re.I).split(",")[0].strip()
    authors = []
    if byline:
        words = byline.split()
        authors.append(
            {
                "first_name": " ".join(words[:-1]) if len(words) > 1 else words[0],
                "last_name": words[-1] if len(words) > 1 else "",
                "email": None,
            }
        )
    return {
        "id": id_,
        "title": title,
        "content": body,
        "date": date,
        "date_source": date_source,
        "raw_date": raw_date,
        "dateline": dateline,
        "places": labels(s, "PLACES"),
        "topics": labels(s, "TOPICS"),
        "authors": authors,
    }


def sources(path):
    path = Path(path)
    if path.is_dir():
        for f in sorted(path.glob("reut2-*.sgm")):
            yield f.name, f.read_text(encoding="latin-1")
    else:
        with zipfile.ZipFile(path) as z:
            for name in sorted(
                n
                for n in z.namelist()
                if Path(n).name.startswith("reut2-") and n.endswith(".sgm")
            ):
                yield name, z.read(name).decode("latin-1")


def iter_articles(path, stats=None):
    for _, text in sources(path):
        if stats is not None:
            stats["files"] += 1
        for attrs, s in BLOCK.findall(text):
            d = article(attrs, s)
            if stats is not None:
                stats["articles"] += 1
                if d["date_source"] != "publication":
                    stats["malformed_time"] += 1
                for t in ("TITLE", "BODY", "DATELINE"):
                    if not field(s, t):
                        stats["missing_raw_" + t.lower()] += 1
                for t in ("title", "content", "dateline"):
                    if not d[t]:
                        stats["missing_clean_" + t] += 1
            yield d


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", default="data/data-project-IR.zip")
    p.add_argument("--output", default="outputs/parsed.jsonl")
    a = p.parse_args()
    stats = Counter()
    ids = set()
    dates = []
    dest = Path(a.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf8") as f:
        for d in iter_articles(a.source, stats):
            if d["id"] in ids:
                raise ValueError("Duplicate id " + d["id"])
            ids.add(d["id"])
            dates.append(d["date"])
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    result = dict(stats, unique_ids=len(ids), min_date=min(dates), max_date=max(dates))
    dest.with_name("parser_stats.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    if len(ids) != 21578:
        raise SystemExit("Unexpected collection size")


if __name__ == "__main__":
    main()
