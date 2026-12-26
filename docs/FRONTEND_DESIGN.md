# India editorial frontend refresh

The interface uses warm ivory and deep ink themes with saffron and muted teal accents. The header, briefing form, story reader and player share system-font typography and local SVG icons. No paid map SDK, external font request or new npm dependency was added.

## Interactive map

All 36 state/UT geometries are selectable using pointer, Enter or Space. Small territory shortcuts, zoom/reset and All India controls are available. Names/capitals come from the backend options registry. Map and form state selection stay synchronized; changing state clears the previous city focus. Selecting a region does not fetch news. Existing filters, source metadata, full ordered story rendering, exact episode inputs and audio controls remain intact.

Network routes are decorative and labelled illustrative. Geometry is a simplified reference map, not a certified survey. See frontend/src/data/INDIA_MAP_LICENSE.md for attribution and rebuilding instructions. The old globe components remain on disk but are no longer imported into the active page.

## Verification

- Backend offline suite: 201 tests run; 199 passed, 2 skipped.
- Chrome frontend suite: 14 passed, including all five language request contracts, map synchronization, keyboard selection, theme persistence, narrow-screen overflow, all-story rendering, MP3 playback/seek/speed/volume/download and episode progress/recovery.
- TypeScript, production build and lint passed. Production JavaScript is about 390 kB before gzip; the active Three.js bundle is removed.
- Restarted frontend and backend: HTTP 200 for page, health and proxied options; 36 state/UT map controls; no Chrome page errors.

External news/model/TTS live output quality was not re-evaluated for this visual-only change.

## Dispatch cover page

Dispatch is the provisional public name, with a local D/broadcast mark and matching favicon. The root page introduces the location/topic-based news briefing workflow with the attributed India geometry, illustrative connections and an informational Indian-channel marquee. The existing studio is directly accessible at /#studio and remains mounted across view changes. Button, keyboard, deliberate left swipe and browser history are supported; vertical gestures do not navigate. The ticker pauses on hover/focus or using its button and becomes static under reduced motion. No external branding assets, services or dependencies were added.

Landing and studio use the same theme preference. Channel names do not imply affiliation or guaranteed provider availability. Trademark/domain availability for the provisional name has not been checked.

Dispatch verification: 17 Chrome tests passed, including the original studio/player tests, landing navigation/history, state and audio preservation, swipe versus vertical gestures, responsive overflow, themes and reduced motion. The offline backend suite ran 201 tests: 199 passed, 2 skipped. TypeScript, production build and lint passed. Live news/model/audio output was not regenerated for this frontend-only change.
