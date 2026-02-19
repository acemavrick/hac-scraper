"""
pure parsing functions — html in, dict out, no side effects.
ported from other/hac_old/parser.py.
"""

import re
from bs4 import BeautifulSoup

_PERC = re.compile(r"[0-9\.%]")


def _acronym(s: str) -> str:
    """first letter of each word, e.g. 'Major Grades' -> 'MG'"""
    return "".join(x[0] for x in re.split(r"[\W_]", s) if x)


def parse_transcript(html: str) -> dict[str, dict]:
    soup = BeautifulSoup(html, "html.parser")

    if "transcript has not been generated" in soup.text:
        return {}

    transcript = {}
    for group in soup.find_all("td", {"class": "sg-transcript-group"}):
        year = group.find(
            "span", {"id": re.compile(r"plnMain_rpTranscriptGroup_lblYearValue_.")}
        ).text.strip()
        grade = group.find(
            "span", {"id": re.compile(r"plnMain_rpTranscriptGroup_lblGradeValue.")}
        ).text.strip()
        building = group.find(
            "span", {"id": re.compile(r"plnMain_rpTranscriptGroup_lblBuildingValue_.")}
        ).text.strip()

        header = group.find("tr", {"class": "sg-asp-table-header-row"})
        col_names = [td.text.strip() for td in header.find_all("td")]
        rows = group.find_all("tr", {"class": "sg-asp-table-data-row"})

        courses = {}
        for row in rows:
            cells = [td.text.strip() for td in row.find_all("td")]
            courses[cells[0]] = {col_names[i]: cells[i] for i in range(len(cells))}

        transcript[year] = {
            "year": year,
            "grade": grade,
            "building": building,
            "courses": courses,
            "total credit": sum(float(c.get("Credit", 0)) for c in courses.values()),
        }

    # gpa + rank (at the bottom of the page)
    gpa_el = soup.find(
        "span", {"id": re.compile(r"plnMain_rpTranscriptGroup_lblGPACum.")}
    )
    rank_el = soup.find(
        "span", {"id": re.compile(r"plnMain_rpTranscriptGroup_lblGPARank.")}
    )
    gpa = gpa_el.text.strip() if gpa_el else ""
    rank_text = rank_el.text.strip() if rank_el else ""
    r, out_of = re.split(r"\s+/\s+", rank_text) if "/" in rank_text else ("", "")

    transcript["summary"] = {
        "gpa": gpa,
        "rank": [r, out_of],
        "total credit": sum(
            float(v["total credit"]) for k, v in transcript.items() if k != "summary"
        ),
    }
    return transcript


def parse_schedule(html: str) -> dict[str, dict]:
    soup = BeautifulSoup(html, "html.parser")

    header_row = soup.find("tr", {"class": "sg-asp-table-header-row"})
    col_names = [td.text.strip() for td in header_row.find_all("td")]
    teacher_col = col_names.index("Teacher")
    col_names.append("Contact")

    schedule = {}
    for row in soup.find_all("tr", {"class": "sg-asp-table-data-row"}):
        cols = row.find_all("td")
        cells = [td.text.strip() for td in cols]

        # grab teacher email if present
        contact = cols[teacher_col].find("a")
        cells.append(contact["href"].strip().replace("mailto:", "") if contact else "")

        schedule[cells[0]] = {col_names[i]: cells[i] for i in range(len(cells))}

    return schedule


def parse_assignments(runs: dict[str, str]) -> dict[str, dict]:
    """
    runs: {run_title: html_string} — one entry per grading period.
    returns parsed assignment data keyed by run, plus an acronyms map.
    """
    all_runs = {}
    acronyms = {}

    for run_title, html in runs.items():
        soup = BeautifulSoup(html, "html.parser")
        classes_to_assignments = {}

        for div in soup.find_all("div", {"class": "AssignmentClass"}):
            link = div.find("a", {"class": "sg-header-heading"})
            class_code = link.text.strip()

            # assignment table
            grid = div.find("div", {"class": "sg-content-grid"})
            table = grid.find("table", {"class": "sg-asp-table"})
            rows = table.find_all("tr")

            parsed = []
            for r_idx, row in enumerate(rows):
                cells = []
                for c_idx, td in enumerate(row.find_all("td")):
                    found = td.find("a")
                    text = (found or td).text.strip()

                    if r_idx > 0:
                        if c_idx == 4:
                            # score — preserve Z/X markers
                            if "Z" in text:
                                text = "Z"
                            elif "X" in text:
                                text = "X"
                        if c_idx == 3:
                            # category — acronymize
                            if text not in acronyms:
                                acronyms[text] = _acronym(text)
                            text = _acronym(text)
                        if c_idx == 9:
                            # percentage — strip the % sign
                            if _PERC.match(text):
                                text = text.rstrip("%")

                    cells.append(text)
                parsed.append(cells)

            # category breakdown table
            cat_div = div.find("div", {"class": "sg-view-quick sg-clearfix"})
            cat_table = cat_div.find("table", {"class": "sg-asp-table"})
            cat_rows = []
            for row in cat_table.find_all("tr"):
                cat_rows.append(
                    [td.text.strip().replace("%", "") for td in row.find_all("td")]
                )

            # format header — add spaces before capitals (e.g. "WeightedGrade" -> "Weighted Grade")
            header = cat_rows.pop(0)
            header = [re.sub(r"([a-z])([A-Z])", r"\1 \2", h).strip() for h in header]

            # acronymize category names (skip totals row at the end)
            for row in cat_rows[:-1]:
                if row[0] not in acronyms:
                    acronyms[row[0]] = _acronym(row[0])
                row[0] = acronyms[row[0]]

            classes_to_assignments[class_code] = {
                "name": class_code,
                "assignments_schema": parsed[0],
                "overview_schema": header,
                "assignments": parsed[1:],
                "overview": cat_rows[:-1],
            }

        all_runs[run_title] = classes_to_assignments

    all_runs["acronyms"] = acronyms
    return all_runs


_TIME_RE = re.compile(r"^\d{1,2}:\d{2}:\d{2}\s*[AP]M$", re.IGNORECASE)


def _group_events(raw: str) -> str:
    """group newline-separated tokens into pipe-delimited events.
    each event is period,status[,time] — a new period number starts a new event."""
    tokens = [t.strip() for t in raw.split("\n") if t.strip()]
    events: list[str] = []
    current: list[str] = []

    for token in tokens:
        # a bare number signals the start of a new event (period)
        if token.isdigit() and current:
            events.append(",".join(current))
            current = [token]
        else:
            current.append(token)

    if current:
        events.append(",".join(current))

    return "|".join(events)


def parse_attendance(months: dict[str, str]) -> dict[str, dict]:
    """
    months: {month_label: html_string} — e.g. {"January 2026": "<html>..."}.
    returns parsed attendance keyed by month name, sorted chronologically.
    """
    attendance = {}

    for label, html in months.items():
        soup = BeautifulSoup(html, "html.parser")
        month_name, year = label.split(" ")
        month_name = month_name.title()

        calendar = soup.find("table", {"id": "plnMain_cldAttendance"})
        dates = {}
        # skip first two rows (headers)
        for row in calendar.find_all("tr")[2:]:
            for day in row.find_all("td"):
                if day.text:
                    key = day.text.strip()
                    title = day.get("title")
                    if title:
                        # group newline-separated tokens into events
                        # each event starts with a period number: pd,status[,time]
                        dates[key] = _group_events(title.strip())

        # only include months that have events
        if dates:
            attendance[month_name] = {"month": month_name, "year": year, "dates": dates}

    # sort by year then month order
    _MONTH_ORDER = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    sorted_keys = sorted(
        attendance.keys(),
        key=lambda m: (attendance[m]["year"], _MONTH_ORDER.index(m)),
    )
    return {k: attendance[k] for k in sorted_keys}
