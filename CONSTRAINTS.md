# CONSTRAINTS: the quality bar for sonify-viz

This is the written bar for any change to this site. Each line says how it is checked. If a change cannot meet a line, the line is not weakened to let it pass; the change waits, and the reason is written in the decision log.

## Floor (every change)

1. **Audio is not changed by site work.** A change to pages, players or cards changes no published audio file and no lock hash. *Check:* the audio SHA-256 manifest before and after; `python scripts/renders.py verify`.
2. **Every published track has a card, and every card matches the lock.** *Check:* `pytest tests/test_cards.py`; `python scripts/export_cards.py --check-published .`.
3. **No requests to other sites.** Fonts, scripts and map libraries are served from this repository. *Check:* a headless page load logs only same-origin requests; no `https://` in a shipped `src` or `@import`.
4. **No withheld values.** Raw values from sources that are not republished (for example, Columbia River DART counts) appear in no published file. *Check:* the withheld-record and private-path greps in `publish_site.sh`.
5. **Accessibility.** axe reports no serious or critical WCAG 2.1 A/AA issue on any page. Small text is at least 4.5:1 against its own background. There is one visible focus ring, touch targets are at least 44 px, Space plays and pauses every player, and nothing plays until the listener presses play.
6. **Links hold.** `tracks.html#<id>`, the album pages and the deep links (`?t=`, `?piece=`, `?year=`) keep working. *Check:* the link list from the last release resolves.
7. **Licences and credits.** Every page that plays or draws data names its sources and licences, and AI assistance is credited on every card.

## Design

8. **Dark when embedded.** Each piece keeps its own ground tint, data colours and picture; the frame (type, controls, header, provenance marks) is shared.
9. **Text without JavaScript.** Headers, track lists and liner notes are static HTML. JavaScript adds playing, not content.
10. **No build step.** Plain ES modules and CSS, Quarto for the shell, Python for generation. There is no bundler and no framework.
11. **Load lightly.** MP3s over 10 MB use `preload="none"`, smaller ones `"metadata"`. There is no animation loop while paused.

## Devices

12. Firefox and Chromium at device pixel ratio 1 and 2, and Firefox on Android. Headless Chromium alone is not a pass.
