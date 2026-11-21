# Speaker notes

The talk is 10 minutes, then 5 minutes of questions. The times below add up to about 10.
The same notes are in the online deck, under each slide. For the commands of the live run
and the backup plan, see `docs/demo.md`.

Before you start: open `slides.pdf` (full screen with F11, arrow keys to move), a PowerShell
window in the project folder, and the dashboard at http://127.0.0.1:8050 in a browser tab.

## 1. Cover (15 s)

Hi, I’m Adam. My project is about earthquakes around Lebanon, Cyprus and Turkey, from 2000
to 2025. The line at the bottom is my real data: one spike per year, as tall as that year’s
count. The tall rust one is 2023.

## 2. The question (45 s)

Read the question once, slowly. Then: I had two kinds of users in mind. People who plan for
earthquakes in Lebanon, like civil protection, municipalities and insurers, and people who
simply felt the one in February 2023. My box also covers parts of Greece, Iraq and Iran, so I
keep two answers apart everywhere: one for the whole region, and one only for Lebanon.

## 3. Two sources (45 s)

Two sources of two different types, both free, no key. USGS is the API: for each year I first
ask how many earthquakes it has, then download them 500 at a time, so I can check that I got all
of them. GeoNames gives files: one with every town of 1,000 people or more in the world, one with
every place in Lebanon. Each one had a catch. The USGS one is why my town names come from
GeoNames. The GeoNames one is the problem I show at the end.

## 4. The pipeline (1 min)

Go left to right. Every response is saved exactly as it arrived, with a manifest that records
the URL, the time, the number of records and a SHA-256 hash, so I can prove nobody edited the raw
files. Staging turns each file into a typed table and flags bad rows without deleting them. Then
every earthquake gets its nearest town and its nearest Lebanese place, by great-circle distance,
and I check that the number of rows did not change. Fourteen data tests run every time. Then the
star schema is loaded, and the dashboard only ever reads that.

## 5. The warehouse (40 s)

The fact table has one row per earthquake: 5,194 rows. Around it are the date, the nearest town,
the nearest Lebanese place and the magnitude band. Every number I show later is a count of these
rows with a filter. SQLite enforces the foreign keys, and the load runs inside one transaction,
so if anything fails half-way, the old warehouse stays as it was.

## 6. Live run (2 min)

Switch to the terminal. If you started the full run at the beginning of the talk, scroll through
it; if not, type the `--skip-extract` command, it takes a few seconds. Point at the four lines.
2023 needed two pages and matches the USGS count. All 26 years are complete. The row counts add
up, with nothing quarantined. And the last line says no table changed since the run before.

## 7. Running it twice (30 s)

That last line in the log is my proof that a re-run changes nothing. I tested it for real: two
full runs, then a clean copy of the repository set up with nothing but my README, and all seven
tables had the same checksums. GitHub also runs the tests and a small run every time I push.

## 8. The region (40 s)

If the dashboard is open, switch to it here and show the same map. 5,194 earthquakes of magnitude
4 or more in 26 years, about 200 a year, or 4,684 without the aftershocks. They sit on the
Hellenic arc south of Crete, on the two big Anatolian faults, and along the Iran–Turkey border.
Almost all the nearest towns are Turkish or Greek; only 12 earthquakes have a Lebanese town as
their nearest town of 1,000 people.

## 9. How often (45 s)

Two years stand out. 2023, because of the two February earthquakes: 339 aftershocks, and even
without them it is still the busiest year. And 2025, which I did not expect: 351 small
earthquakes near Santorini in one month. There was no big mainshock, so my rule does not remove
any of them, and that is right, it was a swarm. On the dashboard, switch Aftershocks to Exclude
and show 2023 dropping while 2025 stays.

## 10. Lebanon (40 s)

For Lebanon: 34 earthquakes came within 100 km of a Lebanese place in 26 years, and 31 of them
were below magnitude 5. Seven came in 2008, inside south Lebanon, less than 2 km from villages.
The closest was 400 metres from Borj Qalaouiyé. The strongest was a 5.2 in August 2024, across
the border in Syria, 76 km from Qarha in Akkar. None of the 34 is an aftershock.

## 11. A problem in the data (1 min 30 s)

This is the problem I want to talk about. My plan was to use the cities1000 file for every
nearest town. When I counted, it had only 50 Lebanese towns inside my box. The reason: GeoNames
has a population figure for only 42 of the 3,723 populated places in Lebanon, and cities1000
only keeps places with more than 1,000 people on record, plus district and governorate seats.
My instructor spotted the same thing in the feedback on my proposal. So for Lebanon I use the Lebanese file itself: all 3,713 populated places,
after removing the abandoned, historical and destroyed ones, and I measure the distance to the
nearest one. It matters: with cities1000 alone, 16 of the 34 earthquakes near Lebanon would have
been described as nearest to a Syrian town.

## 12. Limits and next steps (40 s)

Three things I would change. Magnitudes come in different types and I compare them as published.
The aftershock rule is a simple circle, too small for a rupture as long as the 2023 one. And the
extraction downloads everything each time, when USGS lets you ask only for the events that
changed. Thank you, I am happy to take questions.
