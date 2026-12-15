# ASC Course Explorer — IIT Bombay (Spring 2026–27)

A single-file, offline-capable web app to explore running courses, per-section
grade-distribution history (Autumn, Spring and Summer terms back to 2010), and plan a clash-free timetable.

**Live site:** https://devilevil100.github.io/asc-courses/

- `index.html` — the whole app (data embedded, no dependencies)
- `scrape_courses.py`, `scrape_grades_v2.py` — scrapers for ASC
- `build_site_data.py` + `course_template.html` — rebuild `index.html`
