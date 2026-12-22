# How a fingerprint checker catches a lying browser

The core idea behind a fingerprint checker fits in one sentence: read one
fact two ways and compare. A real browser is internally consistent — every
API that can report a given fact agrees with every other API that can
report the same fact. A spoofed browser has to patch every place that fact
can be read; the checker only has to find the one place that was missed.

The checker's pipeline: the page opens a session and gets a one-time nonce
and a random per-session seed; small "probes" collect values in the main
page, in a Web Worker and in an `about:blank` iframe, each under its own
timeout so one failing probe does not block the others (a probe that
throws or times out is itself a signal, not just noise); the raw results
are sent to the server, sanitized and stored; then pure rule functions (no
browser/network/clock access) evaluate the stored run into a verdict.
Because rules are pure functions over a stored run, fixing a rule can be
re-applied retroactively to every past run without anyone revisiting the
page.

Measured checks (self-written init scripts imitating JS-level antidetects,
Chromium 156 via Playwright, 5 runs per scenario):

- **Cross-context comparison**: the same JS value (e.g. `navigator.platform`)
  read in the page, a Web Worker and an iframe. A `defineProperty` override
  made in the page does not reach the worker or iframe, since each JS realm
  has its own copy of the built-ins — flagged 5/5 runs.
- **Native-function traces**: native getters print `[native code]` via
  `Function.prototype.toString`; JS replacements print their own source
  unless wrapped in a `Proxy` — but a Proxy still leaves side effects (an
  own property where the engine has none, extra stack frames, descriptor
  shape differences) that the checker looks for instead of trusting
  `toString` text.
- **Time zone, read twice**: `Date.prototype.getTimezoneOffset()` and
  `Intl.DateTimeFormat().resolvedOptions().timeZone` must agree; a spoof
  that patches only one of them was flagged 5/5 runs.
- **A reseeded canvas check**: the server issues a random per-session seed,
  the page draws a few single-pixel squares from that seed, and the server
  independently computes the same expected pixels from the same seed — no
  database of real devices is needed, since any difference between the two
  means noise was added. A `getImageData` hook that flips low bits was
  flagged 5/5 runs. (Brave/Firefox/Safari's built-in canvas noise is
  reported as "privacy protection," not spoofing, since it is a declared
  browser feature, not a lie about the device.)
- **A STUN port nobody listens on**: the checker runs a STUN responder on
  one UDP port and keeps a second port silent; a server-reflexive (`srflx`)
  ICE candidate reported for the silent port — or one the live STUN
  server's own log never saw — was made up. A faked WebRTC candidate was
  flagged 5/5 runs.
- **A phone that does maths like a PC**: the CPU's default NaN bit pattern
  differs between x86 and ARM (computed at run time from an actual invalid
  float operation, not the engine's `NaN` literal), and a fixed
  `OfflineAudioContext` render takes different floating-point code paths on
  different processors — both readings come from the real CPU regardless
  of what the User-Agent claims. Desktop Chromium emulating a phone profile
  was flagged across almost every category (JavaScript engine, Client
  Hints, WebGL, audio, fonts) in 5/5 runs.

Limits acknowledged by the checker's author: all six spoofs were
self-written JavaScript-level init scripts, not any commercial antidetect
product; an engine-level (patched-Chromium) spoof answers identically in
every JS realm and would pass most of these specific checks; and the
results come from one browser on one machine, not a measurement of
real-world detection rates. The public report only shows which *areas*
were flagged (e.g. "Canvas," "Time zone"), never which specific rule fired
or its threshold — full findings stay in a private admin view, since a
report naming the exact test and threshold would be a free debugging
service for whoever is building the spoof.
