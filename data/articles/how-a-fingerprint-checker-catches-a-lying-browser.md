# How a fingerprint checker catches a lying browser

Main idea: read one fact two ways and compare. A real browser agrees with itself; a
spoof must patch every place, the checker needs one that was missed.

Pipeline: small probes collect values in the page, a Web Worker and an iframe; the
server stores the run; pure rules give the verdict, so a fixed rule can be applied to
old runs again.

Each check below caught the author's test spoof in 5 of 5 runs (Chromium 156):

- Cross-context: a value such as `navigator.platform` is read in the page, a Web
  Worker and an iframe; a JavaScript override does not reach the other two.
- Native-function traces: replaced functions do not print `[native code]`, and a
  Proxy leaves extra properties and stack frames.
- Time zone read twice: `getTimezoneOffset()` against `Intl.DateTimeFormat`.
- Canvas noise: the server sends a random seed, the page draws pixels from it, and
  the server computes the expected pixels itself. Any difference means noise, with no
  device database. Built-in noise in Brave, Firefox and Safari counts as privacy
  protection.
- Fake WebRTC address: the reported candidate is compared with the STUN server's own
  log.
- A phone that does maths like a PC: NaN bits and audio rendering reveal the real
  processor.

Limits: the spoofs were self-written JavaScript, not commercial products; an
engine-level spoof would pass most of these checks. The public report shows only the
flagged areas, not the rules.
