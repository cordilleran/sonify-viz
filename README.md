# sonify-viz

A learning workbench for turning environmental data into music and pictures. It is a starting scaffold, not a finished instrument: Graham brought the questions, the rivers and the domain knowledge, and Claude Code led the music theory and wrote the code. The site's [How this was made](https://cordilleran.github.io/sonify-viz/about.html) page sets out who did what.

- **Water Year Rings:** two pieces built from one hydrologic year (October 1, 2023 to September 30, 2024) in southern British Columbia, the Granby River at Grand Forks and Okanagan Lake and River. River gauges, weather stations, satellite plant productivity and Wells Dam sockeye counts drive recorded acoustic instruments. A synced "tree ring" page shows the year filling in as you listen.
- **Climate Pair:** two pieces on the global record from 1958 to 2025, one year per bar: CO₂, ocean heat, ENSO, the PDO or AMO, and storm tracks, heard from the Pacific and from the Atlantic. A year-ring spiral on the page draws each year as you hear it: ocean temperature as colour, ENSO as thickness, storms as sparks.
- **Meridian Chorus:** one meridian (100° W) from pole to pole, a voice every 15 degrees of latitude, through one year from solstice to solstice. Day length sets each note; layer 2 adds air, sea and ice.
- **Superior Ice Year:** Lake Superior's 2025-26 ice season, 1 November to 15 June, as eight regional voices on a map of the lake: ice, water temperature, air, sunlight, wind, snow, rain and birds, with the ghost of the lake's median year (v1.1). A 4K shaded-relief figure of the lake floor, with its method and code, is on the page.
- **Flow Regimes:** a drum-led B-side on the interior British Columbia water year. Four exemplar years are four drum voices on 9, 7, 5 and 3-step cycles, entering one per pass over a shared cycle of snow, melt and warmth (8 min 42 s).
- **The Wheel (Arctic Round):** the satellite record of Arctic sea ice, October 1978 to September 2026, one ice year per bar. Eight organ notes turn in a fixed order, one a week, and total ice extent decides how many sound; a cello follows ice volume. It is the first piece in the Arctic Round set.
- **The thinning line (a drum-line B-side of The Wheel):** The Wheel's process rearranged for a drum line, with ten drummers, one per Arctic sea, each falling silent as its ice goes. It plays here (`thinning-line.html`, audio in `arctic-line/`) and, with its map, on the 30 Day Map Challenge site ([Day 25](https://cordilleran.github.io/MapChallenge2026/day-25.html)); its render and page-data scripts are here (`scripts/arctic_genre_full.py drumline --prelude roll`, then `scripts/arctic_genre_viz_export.py`) and rebuild the published audio byte for byte (checked 26 November 2026, from a clean clone and a fresh `fetch_arctic.py` download). Its sound is inspired by the brass-and-drums instrumentation and marching energy of the band Meute; it uses no samples, recordings or transcriptions of their music and is not affiliated with or endorsed by them.
- **Godbout Outlook:** a 15-day forecast from ECMWF's AI model (AIFS), taken from its open data and read at Godbout, Quebec, played as a groove at 126 beats a minute: one bar per six hours, the sun setting the pulse, rain and snow the drum kit, wind the congas and cello, pressure the chords, and loose hand drums for the night. The page is in French first, with an English switch.
- **2424/461:** 2,424 lightning flashes in 461 minutes over the Cariboo and Chilcotin on 30 June 2021, from the GOES-17 lightning mapper, played as thunder, wind and weather. Place a pin, or let it follow the storm, and hear each strike arrive when its sound would reach you. The air around the pin (temperature, pressure, and wind at the ground and aloft) gives the other voices.

**Tool:**

- **Sound Channel Brewer:** a page for choosing which part of a sound carries which variable, by ear. Each cell of a matrix pairs two auditory channels (pitch and loudness, pan and timbre, and others). You hear the pair on seeded random data, or on 14 real series from the pieces: river flow, lake level, temperature and rain, Lake Superior ice, a two-week forecast, ENSO, the PDO and other climate indices, and a century of Kettle River peaks. Fit plays a whole period in one loop; Slice plays a window. Three presets, a score you can copy, and a pair file (JSON) that replays the same sound.

**Site:** <https://cordilleran.github.io/sonify-viz/>

The home page is a songbook: the listener's cut plays six pieces in order, about 45 minutes, each straight into the next, with the fuller takes as long sides below. Every piece shares one audio player (`shared/player.js`), and the running order is one file, `tracks/songbook.yaml`.

## What's here

| Path | Contents |
|---|---|
| `index.qmd`, `listen.qmd`, `methods.qmd`, `styles.scss`, `_quarto.yml` | Quarto website source; GitHub Actions renders and publishes it |
| `listen/` | the Water Year Rings listening companion (one HTML file, no framework), its data, audio and self-hosted fonts; `listen/v1.1/` keeps the v1.1 masters and scores as an earlier edition, named on each card under `editions` and offered by the player's version menu |
| `audio/`, `climate/` | the Climate Pair audio, its generated listening guides, and the spiral visualizer (`viz.js`, one canvas script, no framework, with its data `viz_*.json`) |
| `scripts/` | the Python pipeline: data pulls (including `fetch_aifs_open.py`, ECMWF open data by byte range), harmony and instrument engines, the scores, QA plots, exports for the pages |
| `data/` | cached data used by the pieces; restricted series (Wells Dam counts, sunspots, ocean heat content) are fetched, not stored |
| `figs/` | QA plots: each data lane against each instrument's loudness |
| `samples_manifest.csv` | sources and licences for every instrument and bird recording |
| `tests/` | the engine's and the site's tests (`pytest tests`, about twenty seconds, no samples needed); run on every push, including a check that every file a page loads is listed in `_quarto.yml` |
| `renders.lock.json` | each track's version, seed and content hashes; `python scripts/renders.py verify` re-renders and compares |
| `tracks/` | one card per published track (version, changelog, records, mapping, credits), the album list and `songbook.yaml` (the listener's cut, in order); rendered into `tracks.qmd` by `scripts/export_cards.py` |
| `data/parquet/` | the records as tidy parquet tables, with their data dictionaries (`data-dict.yaml`, [data-dict](https://data-dict.tidyverse.org/) format); the site's build validates the data against them |
| `meridian/`, `superior-ice/`, `flow-regimes/` | the Meridian Chorus, Superior Ice Year and Flow Regimes pages (one HTML file each, no framework), their data and audio; `meridian.qmd`, `superior-ice.qmd` and `regimes.qmd` frame them in the site |
| `godbout/` | Godbout Outlook (a 15-day AIFS forecast played as a groove): the page, its audio and banner; `godbout.qmd` frames it in the site; the saved forecast table is `data/meteogram/` |
| `arctic-bside/` | The Wheel (the first piece in the Arctic Round set): the page, its data and audio, with its own README (sources, per-file terms, how to rebuild); `arctic-round.qmd` frames it in the site |
| `lightning/` | 2424/461: the page, its data (flashes, reanalysis, map layers, relief tiles) and audio; `lightning.qmd` frames it in the site; credits for every source are on the page |
| `sound-channel-brewer/` | the Sound Channel Brewer (plain ES modules and Web Audio, no framework), with its own README; `series.json` holds the real series, each with its source and licence line, built by `scripts/build_brewer_series.py` from `data/`; `sound-channel-brewer.qmd` frames it in the site |
| `shared/` | what the pages share: design tokens, the one audio player (`player.js`, `player.css`), the frame bridge between a wrapper page and its piece (`embed.js`, `embed-host.js`), the mini player in the navbar that keeps the sound going from page to page (`mini.js`, `mini.css`) and `cards.json`, generated from the cards |
| `media/` | short sample clips and videos for announcements (`media/brewer-v4/`: the Sound Channel Brewer's presets and three chosen pairs), rendered from the live page |
| `variants/`, `remixes/` | named variants of a track, and remixes of published tracks (see `CONTRIBUTING.md`) |
| `CONSTRAINTS.md` | the quality bar every change to the site is checked against (audio unchanged unless relocked, every link resolves, nothing loaded from another site, no withheld values) |

## Rebuild

Python 3.13, the packages in `requirements.txt`, `ffmpeg`, and [Quarto](https://quarto.org).

**Hear it first, in a minute, with no downloads:** `pip install -r requirements.txt`, then `python scripts/demo.py`. It plays the Granby River's 2024 water year on synthesizers through the same harmony engine, in about 45 seconds, and writes `rendered/demo_wy2024.wav`.

```bash
pip install -r requirements.txt
cd scripts
python fetch_granby.py             # Granby, Burrell Creek, Billings (cached in data/)
python fetch_okanagan.py           # Okanagan gauges, Summerland, MODIS GPP, Wells Dam (DART)
python fetch_samples.py            # ~500 MB VSCO 2 CE subset + bird recordings -> samples/
python pilot_granby_wy2024.py      # ~30 s to render ~7 min of audio -> rendered/
python pilot_okanagan_wy2024.py
python pilot_check_plot.py granby_wy2024
python export_companion.py         # -> listen/
python fetch_climate.py            # climate records, storm tracks, sea ice, Kettle peaks
python climate_pair.py pacific     # and: atlantic
python climate_check_plot.py pacific
python export_climate_guide.py
python export_climate_viz.py      # data for the spiral visualizer
cd .. && quarto preview
```

Samples go to `samples/` and renders to `rendered/` (both git-ignored); set `SONIFICATION_SAMPLES` or `SONIFICATION_HEAVY` to put them elsewhere. Renders are seeded and, with the pinned packages, repeat byte for byte. Any water year the records cover renders with `python pilot_granby_wy2024.py wy2019`. Godbout Outlook's forecast table is saved in `data/meteogram/`; to pull a run yourself, `fetch_aifs_open.py` documents its pinned `uv run` line (it needs `eccodes`, which `requirements.txt` does not install), and `python scripts/renders.py verify` re-renders the locked pieces and compares hashes. The Sound Channel Brewer needs no build to run: serve its folder (`python3 -m http.server` inside `sound-channel-brewer/`) and open it; `python scripts/build_brewer_series.py` rebuilds its series pack from `data/` (`--check` builds and checks it without writing). To contribute a listening note, a remix or a fix, see `CONTRIBUTING.md`.

## Licences

- **Code:** Mozilla Public License 2.0 (`LICENSE`).
- **Rendered audio and figures:** Water Year Rings is CC BY-SA 4.0 (it incorporates CC BY-SA bird recordings, credited in `samples_manifest.csv`). Climate Pair is CC BY-NC-SA 4.0 (it derives in part from CC BY-NC sunspot data). Flow Regimes and The Wheel are CC BY-SA 4.0, and Godbout Outlook is CC BY 4.0 (ECMWF open data). See `LICENSE-media` for each piece's terms and exceptions.
- **Instrument samples:** VSCO 2 Community Edition, Versilian Studios, CC0, and, for Godbout Outlook, Karoryfer Samples (Big Rusty Drums, War Tuba, Bear Sax), CC0. Not redistributed here; `fetch_samples.py` downloads them.
- **Fonts:** Gloock, Atkinson Hyperlegible and JetBrains Mono, SIL Open Font License 1.1.
- **Data:** Environment and Climate Change Canada / Water Survey of Canada: contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada). NASA MODIS MOD17A2HGF v061 ([doi:10.5067/MODIS/MOD17A2HGF.061](https://doi.org/10.5067/MODIS/MOD17A2HGF.061)) via the ORNL DAAC. Columbia River DART, Columbia Basin Research, University of Washington (Wells Dam data courtesy of Douglas County PUD). ECMWF AIFS Single open data, CC BY 4.0, and the GEBCO 2025 Grid (Godbout Outlook). The Arctic and Flow Regimes sources are in `LICENSE-media`; Climate Pair, 2424/461 and the Sound Channel Brewer list their sources on their pages (the Brewer's in `series.json`, one line per series).

To cite this work, see `CITATION.cff`. Built by Graham Watt with Claude Code.
