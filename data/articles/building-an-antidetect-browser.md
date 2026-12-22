# Building an antidetect browser: a practical guide

An antidetect browser keeps several separate profiles, each with its own
consistent fingerprint. Honest uses: privacy, QA testing on many simulated
devices, and separate work accounts.

- A fingerprint combines ordinary signals (screen, CPU cores, GPU, fonts, time
  zone) that are close to unique together.
- Five layers must tell the same story: network (IP, geolocation), TLS (JA3/JA4),
  HTTP headers, JavaScript APIs, and behaviour.
- JavaScript injection and "stealth" plugins are easy to build and easy to catch:
  an override in the page does not reach a Web Worker or an iframe, and the TLS
  fingerprint stays the same.
- A patched Chromium build changes values natively in the C++ engine, so every
  context gives the same answer. It is the only approach that holds up, but every
  Chrome version means rebasing the patches.
- Golden rule: a value nobody measured on a real device does not go into the
  browser. Checkers know real combinations; an iPhone with an NVIDIA GPU stands out.
- Workflow: collect a fingerprint from a real donor device, validate it, store it in
  a library, build each profile from one donor plus a small noise seed.
- Build loop: pick the exact Chromium version, apply patches as a versioned diff,
  confirm the binary changed, compare with the real device before release.
- Canvas noise must be seeded and the same on every read; random noise is
  detectable. The GPU, fonts and Client Hints must match one real device, and the
  time zone must match the proxy's IP.
