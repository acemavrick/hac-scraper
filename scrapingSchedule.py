from scrapingUtility import *
from bs4 import BeautifulSoup


class ScheduleSubtask(SubTask):
    # scraping schedule data
    def __init__(self, env_data: EnvData, new_page) -> None:
        super().__init__(env_data, SubTaskType.SCHEDULE, new_page)

    async def run(self):
        try:
            await self.download()
            await self.parse()
            return (self.type, True)
        except Exception as e:
            print(f"Error during schedule scraping: {e}")

            return (self.type, False)

    async def download(self):
        page = await self._new_page(self._env_data.context)
        await page.goto(DEF_URLS["schedule"])
        content = await page.content()
        with open(self.type.value + ".html", "w") as f:
            f.write(content)
        # no need to await?
        await page.close()

    async def parse(self):
        with open(self.type.value + ".html", "r") as f:
            content = f.read()
        soup = BeautifulSoup(content, "html.parser")
        headerRow = soup.find("tr", {"class": "sg-asp-table-header-row"})
        colNames = [x.text.strip() for x in headerRow.find_all("td")]
        rows = soup.find_all("tr", {"class": "sg-asp-table-data-row"})
        tableSchedule = []
        teacherCol = colNames.index("Teacher")
        for r in rows:
            cols = r.find_all("td")
            tableSchedule.append([x.text.strip() for x in cols])
            # find contact info
            contact = cols[teacherCol].find("a")
            if contact:
                tableSchedule[-1].append(
                    contact.get("href").strip().replace("mailto:", "")
                )
            else:
                tableSchedule[-1].append("")

        # build dict (for JSON dumping)
        scheduleDict = {}
        for row in tableSchedule:
            scheduleDict[row[0]] = {
                colNames[i]: row[i] for i in range(1, len(colNames))
            }

        # dump
        with open(self.type.value + ".out", "wb") as f:
            f.write(orjson.dumps(scheduleDict))
