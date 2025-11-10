# HAC Scraper

An api that can be queried to return JSON data scraped from PowerSchool's Home Access Center

## Roadmap
- [ ] Rewrite the scraping process
  - [x] Login
  - [x] Set up async tasks for scraping
  - [ ] Simplify concurrency
  - [x] Schedules
    - [x] Downloading
    - [x] Parsing
    - [x] Output
  - [ ] Attendance
    - [ ] Downloading
    - [ ] Parsing
    - [ ] Output
  - [ ] Transcripts
    - [ ] Downloading
    - [ ] Parsing
    - [ ] Output
- [ ] Rewrite the API
  - [x] Convert to multiprocessing to run the scraping
  - [ ] Implement better process management and tracking
- [ ] Deploy