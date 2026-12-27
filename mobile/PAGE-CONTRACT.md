# The hub's page and the phone app

The app's window (iOS `App/Hub/HubWindow.swift`, Android `hubview/HubWindow.kt`) shows the hub's own page. What the two
tell each other is listed here; a change to any of it is a change to both sides, and phones keep earlier builds of the
app for months, so the page keeps answering the earlier ones too.

## What the page tells the app

| What | Where on the page | What the app does with it |
|---|---|---|
| It is the hub's page, styled | `document.styleSheets.length > 0` once loaded (the main page and the sign-in page carry their styles) | only then the window reads the rest; a page without a sheet (an error the proxy answered, a blank one) is not the hub's yet |
| Its state | `html[data-hub-state]` (below) | its loading screen stays until the hub's state is on the page |
| It keeps the safe area itself | `meta[name=viewport]` has `viewport-fit=cover` (first-paint.js, in the app only) | the window reaches the screen's edges |
| "Hubs" is in its ☰ menu | `html.app-switch` | with one hub on the phone the window drops its own strip |
| It switches hubs itself | `meta[name=hub-app-switcher]` content `page` | the window drops its strip; the page's button asks for the menu |
| The menu of hubs, at a rectangle | message channel `hubSwitch` (iOS `webkit.messageHandlers`, Android a web message listener; the hub's origin, main frame only) | the window shows its menu of hubs there |

### `html[data-hub-state]`

The page's own word on its state, taken from its state, not from its markup (`modules/web/static/js/appstate.js`): a
redesign of the page does not move the moment the app's loading screen goes.

- It is on from the first paint (`first-paint.js`), empty. A page without the attribute is an earlier hub's.
- `""` — the hub's state is not on the page yet: connecting, or its first snapshot is on its way. The app waits.
- `off` — the same, and the stream failed: the page tries again. The app waits.
- `cached` — the hub as last seen on this phone, drawn from the page's store while the stream is on its way. The app
  lifts its screen.
- `kept` — the same, drawn from the app's keeper of the stream (its last frame, `AgentsHubData/1`; spec d3626933 §2.2)
  while the hub is reached. The app lifts its screen, as on `cached`.
- `ok` — the list is drawn from the hub's first snapshot; it stays `ok` through a reconnect. The hub's message pages that
  have nothing to wait for (its sign-in page with no form) say `ok` as well. The app lifts its screen.
- `signin` — the hub's sign-in form. The app lifts its screen; the form is what the person sees.

The app reads it with one probe, the same text in both windows (`mobile/test/stateprobe.test.mjs` holds them equal).
A value the app does not know lifts its screen as `ok` does: phones keep their builds, so a new value can only mean
"the page is there"; waiting is `""` and `off` only.

### When the page reloads itself

A page behind the hub (another version of its files or of the hub) does not reload while the person sees it
(`modules/web/static/js/quietreload.js`): a window keeps the last picture of a reloading page and scrolls it with nobody to
draw what comes. Nor at its start: it draws the hub first, the new files take seconds on a slow way. Only a page whose
cache lost some of its files, so that they came from the hub of today, loads itself anew at once, once per version, and
one whose plugin was switched off or removed: its code goes only with the page. Any other
waits until it is hidden and the hub answers, or for a press on its banner; then a still plate covers the page before it
goes.
A page that reloads itself anyway (an earlier hub's, the sign-in, a plugin) gets the app's loading screen over it from the
moment its new document came until it says its state, as at the open; earlier builds left its last picture.

### For earlier builds of the app and earlier hubs

Before `data-hub-state` the app read the page's marks: the sign-in form (`form[action="/signin"]`), the connection mark
(`#conn .dot[data-s]`: `wait`, `ok`, `warn`, `off`; no `#conn` at all — nothing to wait for), `html[data-snap]` (empty
from the start, `1` from the first snapshot) and `html.from-cache`. The page keeps them as they were for the builds
that still read them; this app reads them only on a page without `data-hub-state`, an earlier hub's.
`tests/test_web_e2e.py` (`test_the_page_says_its_state_to_the_phone_app_at_the_moments_its_marks_did`) checks that the
two answers are the same after every change of the page.

## What the app tells the page

| What | Where | What the page does with it |
|---|---|---|
| It is the app's window | User-Agent `AgentsHub/<version> (iOS)` or `(Android)` | `html.in-app`: the page's own safe area, phone gestures |
| It takes "Hubs" from the page | User-Agent `AgentsHubSwitch/1` | `html.app-switch`, "Hubs" in ☰ |
| It keeps the hub's store and deletes it when the hub is forgotten | User-Agent `AgentsHubCache/1` | the page keeps its first screen (appcache.js) |
| Where the hub's Files live | `window.__hubFilesOrigin` (read-only, before the page) | links into Files |
| The name and the colour the phone gave the hub | `window.__hubAppName`, `window.__hubAppColor` (`#rrggbb`) | the page's switcher of hubs |
