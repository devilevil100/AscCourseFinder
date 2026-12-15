#!/usr/bin/env python3
"""Scrape running courses for every department from ASC IITB into a CSV."""
import csv, os, sys, time, urllib.parse, urllib.request
from bs4 import BeautifulSoup

YEAR, SEMESTER = "2026", "2"  # Spring 2026-27
COOKIE = os.environ["ASC_COOKIE"]  # full Cookie header from a logged-in ASC session
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36")

# (deptcd sent to server, human-readable department name)
DEPTS = [
    ("AE,AES", "Aerospace Engineering"),
    ("BS,BT,BM,BB,BBS", "Biosciences and Bioengineering"),
    ("CE,CES", "Civil Engineering"),
    ("CH,CHS", "Chemistry"),
    ("CL,CLS", "Chemical Engineering"),
    ("CS,CSS", "Computer Science and Engineering"),
    ("DH", "Koita Centre for Digital Health"),
    ("DS", "Centre for Machine Intelligence and Data Science"),
    ("EC", "Economics"),
    ("EE,EES", "Electrical Engineering"),
    ("EN,ENS", "Energy Science and Engineering"),
    ("ENT", "Desai Sethi School of Entrepreneurship"),
    ("ES,ESS", "Environmental Science and Engineering"),
    ("ET,ETS", "Centre for Educational Technology"),
    ("GNR,NR", "Centre of Studies in Resources Engineering"),
    ("GP", "Applied Geophysics"),
    ("GS,GP,GSS", "Earth Sciences"),
    ("HS,HSS", "Humanities and Social Sciences"),
    ("ID,DE,DEP", "IDC School of Design"),
    ("IE,IES", "Industrial Engineering and Operations Research"),
    ("MA,SI,MAS", "Mathematics/ASI"),
    ("ME,MES", "Mechanical Engineering"),
    ("MG,MGT,MNG,SOM,IWE,MGS", "Shailesh J. Mehta School of Management"),
    ("MMM", "Materials, Manufacturing, and Modelling"),
    ("MM,MMS", "Metallurgical Engineering and Materials Science"),
    ("MS", "Makerspace"),
    ("PH,PHS", "Physics"),
    ("PS,PSS", "Ashank Desai Centre for Policy Studies"),
    ("SC,SCS", "Centre for Systems and Control"),
    ("TD,TDE,TDO,TDS", "Centre for Technology Alternatives for Rural Areas"),
]

COLS = ["Sr no.", "Type", "Course Code", "Course Name", "Course Type",
        "Course content category", "Instructor(s)", "Venue", "Slot",
        "Division", "Biometric Attendance Enabled?", "Registration Limit",
        "Restrictions", "Division Definition"]


def fetch(deptcd):
    url = ("https://asc.iitb.ac.in/academic/utility/RunningCourses.jsp?"
           + urllib.parse.urlencode({"deptcd": deptcd, "year": YEAR,
                                     "semester": SEMESTER}))
    req = urllib.request.Request(url, headers={
        "Cookie": COOKIE, "User-Agent": UA,
        "Referer": "https://asc.iitb.ac.in/academic/utility/allDept.jsp",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def parse(html):
    """Return list of course rows (each a list of 14 cell strings).

    ASC dropped the 'Biometric Attendance Enabled?' column (index 10) from the
    2026-27 pages, so 13-cell rows are padded with an empty value there."""
    soup = BeautifulSoup(html, "lxml")
    table = next((t for t in soup.find_all("table")
                  if t.find("tr") and "Course Code" in t.find("tr").get_text()
                  and "Sr no" in t.find("tr").get_text()), None)
    if table is None:
        return []
    rows = []
    for r in table.find_all("tr"):
        cells = r.find_all(["td", "th"], recursive=False)
        if len(cells) not in (13, 14):
            continue
        txt = [c.get_text(" ", strip=True) for c in cells]
        if not txt[0].isdigit():      # skip header / nested-table rows
            continue
        if len(txt) == 13:
            txt.insert(10, "")        # missing biometric column
        rows.append(txt)
    return rows


def main():
    out = "iitb_courses_2026_sem2.csv"
    total = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Department Prefix", "Department"] + COLS)
        for deptcd, name in DEPTS:
            try:
                rows = parse(fetch(deptcd))
            except Exception as e:
                print(f"  !! {deptcd} FAILED: {e}", file=sys.stderr)
                continue
            for row in rows:
                w.writerow([deptcd, name] + row)
            total += len(rows)
            print(f"  {deptcd:24s} {name[:40]:40s} {len(rows):4d} courses")
            time.sleep(1.0)           # be polite to the server
    print(f"\nDone: {total} courses -> {out}")


if __name__ == "__main__":
    main()
