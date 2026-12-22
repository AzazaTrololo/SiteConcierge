# Building an antidetect browser: a practical guide

A fingerprint is built from many ordinary, individually common signals
(screen size, CPU core count, GPU, fonts, time zone) that become close to
unique in combination. An antidetect browser lets one person keep several
separate profiles, each with a believable, consistent fingerprint. The
honest uses are privacy, QA testing a site on many simulated devices, and
running separate work accounts that should not be linked.

The fingerprint spans five layers that all have to tell the same story:
network (IP, ASN, geolocation), the TLS handshake (JA3/JA4), HTTP headers
(User-Agent, Client Hints), JavaScript APIs (navigator, screen, canvas,
WebGL, audio, fonts), and behaviour (mouse/typing patterns).

There are three ways to change a fingerprint. JavaScript injection/extensions
are the easiest to build but the easiest to catch: an override made in the
page does not reach a Web Worker or an iframe, so a checker comparing the
same value in different JavaScript contexts catches the mismatch
immediately, and the TLS fingerprint is untouched either way. Off-the-shelf
"stealth" plugins share the same weakness. A patched Chromium build,
changing the values natively in the C++ engine, is the only approach that
holds up: every context (page, worker, iframe, service worker) reads the
same patched engine, so there is nothing to compare against.

The golden rule for choosing values: "a value nobody measured on a real
device does not go into the browser." Checkers hold large databases of real
hardware/software combinations; invented ones (an iPhone reporting an
NVIDIA GPU, a desktop CPU count on a phone profile) are easy to flag. The
practical workflow is: collect a full fingerprint from a real donor device,
validate it for internal consistency, store it in a donor library, and
build each profile from one donor plus a small per-profile noise seed —
never from invented values.

Building the browser itself is a disciplined loop: pick the exact Chromium
version of the reference device, fetch and build the source, apply your
patches as a versioned diff (never just in the working tree), confirm the
binary actually changed (a fresh `chrome.dll`/`chrome` timestamp, not just a
"success" message from the build tool), then run the probes/acceptance
stand against a real device and only release once the values match.

Key surfaces that must be changed consistently: `navigator` properties and
User-Agent Client Hints (the JS value, the HTTP headers and the worker
value must all agree); screen geometry (must respect real OS chrome like a
40px taskbar); canvas (the usual defence is per-profile, seeded,
deterministic noise applied on every read path — undetectable but
deterministic, since random/unseeded noise is itself detectable);
WebGL/WebGPU (vendor, renderer and extension list must belong to one real
GPU); fonts (must hide fonts not in the profile and show the ones that are,
on every code path); time zone/language (must match the proxy's IP
geolocation); and WebRTC (stock Chromium/Firefox do not send UDP through a
SOCKS5 proxy by default, so a naive setup leaks the real IP via a STUN
server-reflexive candidate even behind a proxy — see "What your SOCKS5
proxy doesn't carry").

Public fingerprint checkers (CreepJS, BrowserLeaks, Pixelscan/BrowserScan,
the FingerprintJS demo, Whoer/IPHey, JA3/JA4 pages) all run roughly the
same pipeline: collect values from every JS context, check each value is
physically real, cross-check pairs of values (UA vs. platform, GPU vs. its
limits, IP vs. time zone), look for the traces a JavaScript hook leaves
behind, check stability across repeated reads, and compare against a
database of real devices.
