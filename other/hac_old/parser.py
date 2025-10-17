import re

from bs4 import BeautifulSoup

from hac.ux import *

MODULE_META = ["parser", "cyan"]
DECIMAL_PATTERN = re.compile(r"[0-9\.]")
PERC_PATTERN = re.compile(r'[0-9\.%]')


def acryonym(string: str) -> str:
    return "".join(x[0] for x in re.split(r"[\W_]", string) if x)


async def parse_assignments(task, pretty: bool = False) -> None:
    # Import Task class here to avoid circular imports

    if not task.scraper_out:
        error_msg = f"(Assignments) Scraper data for {task.id} is empty."
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")
        return

    log_info(MODULE_META, f"Parsing assignments for {task.id}...")
    task.set_status(TaskStatus.PARSING)

    try:
        # out is formatted similar to attendance, with run : html
        scraped_runs = task.scraper_out
        task.clear_scraper_out()

        all_runs = {}
        acronyms = {}
        for key, html in scraped_runs.items():
            soup = BeautifulSoup(html, "html.parser")
            assignmentclass_divs = soup.find_all("div", {"class": "AssignmentClass"})
            classesToAssignments = {}
            for ascls in assignmentclass_divs:
                link = ascls.find("a", {"class": "sg-header-heading"})
                classcode = link.text.strip()

                contentgrid = ascls.find("div", {'class': 'sg-content-grid'})
                assignment_table = contentgrid.find("table", {'class': 'sg-asp-table'})
                assignment_rows = assignment_table.find_all("tr")

                parsed_rows = []
                for r, row in enumerate(assignment_rows):
                    # each assignment (unless header, which is r == 0)
                    cols = row.find_all("td")
                    parsed_cols = []
                    for c, td in enumerate(cols):
                        # for each column
                        if found := td.find("a"):
                            # if it is a link, just use the link tetdt
                            td = found
                        text = td.text.strip()

                        # column-based formatting
                        if r > 0:
                            if c == 4:
                                # score column
                                # there is a difference between Z, X, and 0.0, so preserve those
                                if "Z" in text:
                                    text = "Z"
                                elif "X" in text:
                                    text = "X"

                            if c == 3:
                                # cat column, acronymize it
                                if text not in acronyms:
                                    acronyms[text] = acryonym(text)
                                text = acryonym(text)

                            if c == 9:
                                # percentage column
                                if PERC_PATTERN.match(text):
                                    text = text[:-1]
                        parsed_cols.append(text)
                    parsed_rows.append(parsed_cols)

                # parse category breakdown
                catrows = []
                cat_tbl = ascls.find("div", {'class': 'sg-view-quick sg-clearfix'}).find("table",
                                                                                         {'class': 'sg-asp-table'})
                for row in cat_tbl.find_all("tr"):
                    r = []
                    for c in row.find_all("td"):
                        text = c.text.strip()
                        text = text.replace("%", "")
                        r.append(text)
                    catrows.append(r)

                # format the header row
                hrow = catrows.pop(0)
                for i in range(len(hrow)):
                    processed = hrow[i]
                    # add whitespace between any capital letters
                    processed = re.sub(r"([a-z])([A-Z])", r"\1 \2", processed)
                    # remove any trailing whitespace
                    hrow[i] = processed.strip()

                # acronymize the category rows (first col)
                for x in catrows[:-1]:
                    if x[0] not in acronyms:
                        acronyms[x[0]] = acryonym(x[0])
                    x[0] = acronyms[x[0]]

                classdict = {'name': classcode,
                             'assignments_schema': parsed_rows[0],
                             'overview_schema': hrow,
                             'assignments': parsed_rows[1:],
                             'overview': catrows[:-1]
                             }
                classesToAssignments[classcode] = classdict
            all_runs[key] = classesToAssignments

        all_runs["acronyms"] = acronyms
        task.json_out = json.dumps(all_runs, indent=4 if pretty else None)
        task.status = TaskStatus.COMPLETE
        log_good(MODULE_META, f"Parsed assignments for {task.id}.")
    except Exception as e:
        error_msg = f"Failed to parse assignments for {task.id}: {str(e)}"
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")


async def parse_schedule(task: Task, pretty: bool = False) -> None:
    if not task.scraper_out:
        error_msg = f"(Schedule) Scraper data for {task.id} is empty."
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")
        return

    log_info(MODULE_META, f"Parsing schedule for {task.id}...")
    task.set_status(TaskStatus.PARSING)

    try:
        soup = BeautifulSoup(task.scraper_out, "html.parser")
        task.clear_scraper_out()

        headerRow = soup.find("tr", {"class": "sg-asp-table-header-row"})
        colNames = [x.text.strip() for x in headerRow.find_all("td")]
        rows = soup.find_all("tr", {"class": "sg-asp-table-data-row"})
        tableSchedule = []
        teacherCol = colNames.index("Teacher")
        colNames.append("Contact")
        for r in rows:
            cols = r.find_all("td")
            tableSchedule.append([x.text.strip() for x in cols])
            # find any contact info
            # <a href="mailto:email">name</a>
            contact = cols[teacherCol].find("a")
            if contact:
                tableSchedule[-1].append(contact["href"].strip().replace("mailto:", ""))
            else:
                tableSchedule[-1].append("")

        scheduleDict = {}
        for row in tableSchedule:
            scheduleDict[row[0]] = {colNames[i]: row[i] for i in range(len(row))}

        task.json_out = json.dumps(scheduleDict, indent=4 if pretty else None)
        task.status = TaskStatus.COMPLETE
        log_good(MODULE_META, f"Parsed schedule for {task.id}.")
    except Exception as e:
        error_msg = f"Failed to parse schedule for {task.id}: {str(e)}"
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")


async def parse_transcript(task: Task, pretty: bool = False) -> None:
    if not task.scraper_out:
        error_msg = f"(Transcript) Scraper data for {task.id} is empty."
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")
        return

    log_info(MODULE_META, f"Parsing transcript for {task.id}...")
    task.set_status(TaskStatus.PARSING)

    try:
        soup = BeautifulSoup(task.scraper_out, "html.parser")
        task.clear_scraper_out()

        # check if there is no transcript
        if "transcript has not been generated" in soup.text:
            # todo fix handling transcript errors
            #   handle errors if transcript returns 404 or says "transcript has not been generated"
            log_info(MODULE_META, f"Transcript for {task.id} has not been generated.")
            task.json_out = "{}"
            task.status = TaskStatus.COMPLETE
            return

        transcriptgroupTags = soup.find_all("td", {"class": "sg-transcript-group"})
        transcript = {}
        for groupTag in transcriptgroupTags:
            year = groupTag.find("span", {"id": re.compile("plnMain_rpTranscriptGroup_lblYearValue_.")}).text.strip()
            grade = groupTag.find("span", {"id": re.compile("plnMain_rpTranscriptGroup_lblGradeValue.")}).text.strip()
            building = groupTag.find("span",
                                     {"id": re.compile("plnMain_rpTranscriptGroup_lblBuildingValue_.")}).text.strip()

            header = groupTag.find("tr", {"class": "sg-asp-table-header-row"})
            colNames = [x.text.strip() for x in header.find_all("td")]
            table = []
            rows = groupTag.find_all("tr", {"class": "sg-asp-table-data-row"})
            for row in rows:
                cols = row.find_all("td")
                table.append([x.text.strip() for x in cols])

            courseDict = {}
            for row in table:
                courseDict[row[0]] = {colNames[i]: row[i] for i in range(len(row))}

            YearEntry = {
                "year": year,
                "grade": grade,
                "building": building,
                "courses": courseDict,
                "total credit": sum(float(course["Credit"]) for course in courseDict.values())
            }

            transcript[year] = YearEntry

        gpa = soup.find("span", {"id": re.compile("plnMain_rpTranscriptGroup_lblGPACum.")}).text.strip()
        rank = soup.find("span", {"id": re.compile("plnMain_rpTranscriptGroup_lblGPARank.")}).text.strip()
        r, outof = re.split("\\s+/\\s+", rank)

        transcript["summary"] = {
            "gpa": gpa,
            "rank": [r, outof],
            "total credit": sum(float(x["total credit"]) for x in transcript.values()),
        }

        task.json_out = json.dumps(transcript, indent=4 if pretty else None)
        task.status = TaskStatus.COMPLETE
        log_good(MODULE_META, f"Parsed transcript for {task.id}.")
    except Exception as e:
        error_msg = f"Failed to parse transcript for {task.id}: {str(e)}"
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")


async def parse_attendance(task: Task, pretty: bool = False) -> None:
    if not task.scraper_out:
        error_msg = f"(Attendance) Scraper data for {task.id} is empty."
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")
        return

    log_info(MODULE_META, f"Parsing attendance for {task.id}...")
    task.set_status(TaskStatus.PARSING)

    try:
        attendance = {}

        # task.scraper_out is a dictionary of month:html
        for key, html in task.scraper_out.items():
            soup = BeautifulSoup(html, "html.parser")
            month, year = key.split(" ")
            month = month.title()

            dateTable = {}
            calendarElement = soup.find("table", {"id": "plnMain_cldAttendance"})
            rows = calendarElement.find_all("tr")[2:]
            # skip the first two rows as they are headers
            for r in rows:
                cols = r.find_all("td")
                for day in cols:
                    if day.text:
                        key = day.text.strip()
                        title = day.get("title")
                        if not title:
                            dateTable[key] = ""
                        else:
                            title = title.strip().replace("\n", ",")
                            dateTable[key] = title

            monthObj = {"month": month, "year": year, "dates": dateTable}
            attendance[month] = monthObj

        # sort the attendance by month and year
        months = ["January", "February", "March", "April", "May", "June", "July",
                  "August", "September", "October", "November", "December"]

        keys = sorted(attendance.keys(), key=lambda x: (attendance[x]["year"], months.index(x)))
        attendance = {key: attendance[key] for key in keys}

        task.json_out = json.dumps(attendance, indent=4 if pretty else None)
        task.status = TaskStatus.COMPLETE
        log_good(MODULE_META, f"Parsed attendance for {task.id}.")
    except Exception as e:
        error_msg = f"Failed to parse attendance for {task.id}: {str(e)}"
        log_error(MODULE_META, error_msg)
        task.set_error(error_msg, error_type="parsing")
