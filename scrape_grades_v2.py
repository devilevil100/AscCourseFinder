#!/usr/bin/env python3
"""Fetch grade stats for EVERY course code (2024 & 2025, sem 2), cache each
response to disk, classify why a course has/hasn't data, and emit:
  - iitb_grade_coverage.csv     (one row per course-year: status)
  - iitb_grade_sectionwise.csv  (one row per course-year-section, raw grade counts, NO avg)
Re-run is cheap: cached HTML on disk is reused instead of re-fetching.
"""
import csv, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup

PRIMARY = [("2024", "2"), ("2025", "2")]          # Spring 2025, Spring 2026
# Used only for courses with no primary-term data (new / autumn-only / older):
FALLBACK = [("2025", "1"), ("2024", "1"), ("2023", "2"), ("2023", "1"),
            ("2022", "2"), ("2022", "1"), ("2021", "2"), ("2021", "1"),
            ("2020", "2"), ("2020", "1"), ("2019", "2"), ("2019", "1"),
            *[(str(y), sm) for y in range(2018, 2009, -1) for sm in ("2", "1")],
            *[(str(y), sm) for y in range(2025, 2018, -1) for sm in ("3", "4")]]
WORKERS = 6
CACHE = "grade_cache"
COOKIE = os.environ["ASC_COOKIE"]  # full Cookie header from a logged-in ASC session
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36")
REFERER = ("https://asc.iitb.ac.in/academic/Grading/statistics/"
           "gradstatistics.jsp?57XGAhPVwbR53lbQ4FqdRYkAJMCKe6HK3GapesiydmU%3D")

GRADES = ["AA", "AB", "AC", "AD", "AP", "BB", "BC", "BD", "CC", "CD", "DD",
          "PP", "NP", "FF", "FR", "DX", "DR", "II", "W", "AU", "PD", "NC"]
GRADE_RE = re.compile(r"\b(" + "|".join(GRADES) + r")\b\s+(\d+)")


def cache_path(code, year, sem):
    safe = re.sub(r"[^A-Za-z0-9]", "_", code)
    return os.path.join(CACHE, f"{safe}_{year}_s{sem}.html")


def fetch(code, year, sem):
    p = cache_path(code, year, sem)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, encoding="utf-8") as f:
            return f.read()
    url = ("https://asc.iitb.ac.in/academic/Grading/statistics/"
           "gradstatforcrse.jsp?" + urllib.parse.urlencode(
               {"year": year, "semester": sem,
                "txtcrsecode": code, "submit": "SUBMIT"}))
    req = urllib.request.Request(url, headers={
        "Cookie": COOKIE, "User-Agent": UA, "Referer": REFERER,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    if "hcaptcha" in html.lower():
        raise SystemExit("ASC session expired (login page returned) - refresh ASC_COOKIE")
    with open(p, "w", encoding="utf-8") as f:
        f.write(html)
    return html


def classify(txt):
    if "Invalid Access" in txt:
        return "INVALID_ACCESS"
    if "Total Grades Given" in txt:
        return "HAS_DATA"
    if re.search(r"is NOT offered", txt):
        return "NOT_OFFERED"
    if "Course wise Statistics" in txt:
        return "OFFERED_NO_GRADES"
    return "OTHER"


def parse_sections(txt):
    parts = re.split(r"Total Grades Given for(?: section)?\s*"
                     r"([A-Za-z0-9]*)\s*are\s+(\d+)", txt)
    out, seen = [], set()
    i = 1
    while i + 1 < len(parts):
        sec = parts[i].strip() or "ALL"
        total = parts[i + 1]
        body = parts[i + 2] if i + 2 < len(parts) else ""
        grades = {g: int(c) for g, c in GRADE_RE.findall(body)}
        key = (sec, total)
        if key not in seen:
            seen.add(key)
            out.append((sec, total, grades))
        i += 3
    return out


def main():
    os.makedirs(CACHE, exist_ok=True)
    codes = {}
    for r in csv.DictReader(open("iitb_courses_2026_sem2.csv")):
        c = r["Course Code"].replace(" ", "")
        if c not in codes:
            codes[c] = (r["Department Prefix"], r["Department"],
                        r["Course Code"], r["Course Name"])
    def work(job):
        code, year, sem = job
        try:
            html = fetch(code, year, sem)
            txt = re.sub(r"\s+", " ", BeautifulSoup(html, "lxml")
                         .get_text(" ", strip=True))
            status = classify(txt)
            secs = parse_sections(txt) if status == "HAS_DATA" else []
            name = None
            m = re.search(r"Course Name\s+(.*?)\s+(?:Total Grades Given|"
                          r"[A-Z]{2,4}\s?\d+[A-Z]* is NOT|Home|\Z)", txt)
            if m:
                name = m.group(1).strip()
            return code, year, status, name, secs, None, sem
        except Exception as e:
            return code, year, "FETCH_ERROR", None, [], str(e), sem

    def run(jobs):
        out, done = [], 0
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = {ex.submit(work, j): j for j in jobs}
            for fut in as_completed(futs):
                out.append(fut.result())
                done += 1
                if done % 200 == 0:
                    print(f"  ...{done}/{len(jobs)}", file=sys.stderr)
        return out

    jobs = [(c, y, sm) for c in codes for y, sm in PRIMARY]
    print(f"pass 1: {len(codes)} codes x {len(PRIMARY)} terms = {len(jobs)} lookups",
          file=sys.stderr)
    results = run(jobs)
    have = {r[0] for r in results if r[2] == "HAS_DATA"}
    missing = [c for c in codes if c not in have]
    jobs = [(c, y, sm) for c in missing for y, sm in FALLBACK]
    print(f"pass 2: {len(missing)} codes without data x {len(FALLBACK)} terms "
          f"= {len(jobs)} lookups", file=sys.stderr)
    results += run(jobs)

    # coverage report
    from collections import Counter
    counts = Counter(r[2] for r in results)
    with open("iitb_grade_coverage.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Department Prefix", "Department", "Course Code",
                    "Course Name", "Year", "Semester", "Status", "Sections"])
        for code, year, status, name, secs, err, sem in sorted(
                results, key=lambda x: (x[0], x[1], x[6])):
            dp, dept, disp, dname = codes[code]
            w.writerow([dp, dept, disp, name or dname, year, sem,
                        status, ",".join(s[0] for s in secs)])

    # section-wise grades, long format, NO avg
    grade_cols = GRADES
    with open("iitb_grade_sectionwise.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Department Prefix", "Department", "Course Code",
                    "Course Name", "Year", "Semester", "Section",
                    "Total Graded"] + grade_cols)
        rows = []
        for code, year, status, name, secs, err, sem in results:
            if status != "HAS_DATA":
                continue
            dp, dept, disp, dname = codes[code]
            for sec, total, grades in secs:
                rows.append([dp, dept, disp, name or dname, year, sem,
                             sec, total] + [grades.get(g, "") for g in grade_cols])
        rows.sort(key=lambda r: (r[2], r[4], r[5], r[6]))   # code, year, section
        w.writerows(rows)

    print("\n=== COVERAGE (course-year lookups) ===")
    for k, v in counts.most_common():
        print(f"  {k:18s} {v}")
    codes_with_data = len({r[0] for r in results if r[2] == "HAS_DATA"})
    print(f"\nunique codes with grade data: {codes_with_data}/{len(codes)}")
    print(f"section-wise rows written: {len(rows)}")


if __name__ == "__main__":
    main()
