# What your SOCKS5 proxy doesn't carry: UDP, QUIC and WebRTC

Measured with a STUN server and fingerprint checker, using stock Chromium
156 and Firefox 151 behind a SOCKS5 proxy:

- **Stock browsers do not send UDP through SOCKS5.** The SOCKS5 protocol
  can carry UDP, but only if the client explicitly asks for it with a
  separate command (UDP ASSOCIATE). Neither browser did, in these runs —
  all UDP traffic went directly, around the proxy.
- **With default settings, WebRTC leaks the real IP even behind the
  proxy.** The browser sends its STUN request over UDP directly rather
  than through the proxy, and the STUN server's reply becomes a
  server-reflexive (`srflx`) ICE candidate carrying the visitor's real
  public address — a value a page's JavaScript can read directly via
  `RTCPeerConnection`.
- **Hardened settings stop the leak by disabling WebRTC's direct-UDP path,
  not by fixing it.** Chromium's
  `--webrtc-ip-handling-policy=disable_non_proxied_udp` and Firefox's
  `media.peerconnection.ice.proxy_only` both reduced the gathered ICE
  candidates to zero. Nothing leaks, but WebRTC can no longer connect at
  all unless a TURN relay over TCP is available — and a browser that
  gathers zero candidates of any kind, or is missing `RTCPeerConnection`
  entirely, is itself an unusual, flaggable state.
- **QUIC/HTTP-3 is not used behind a SOCKS5 proxy.** Every page load
  behind the proxy stayed on HTTP/2 over TCP in these runs; HTTP/3 only
  appeared on a direct (non-proxied) connection.
- **Local addresses stay hidden either way.** Chrome's default mDNS
  (`.local` hostname) obfuscation for host ICE candidates means the LAN
  address is not what leaks — the server-reflexive (public) candidate is
  the leak that matters here.

Net effect for anyone relying on a SOCKS5 proxy alone for IP protection:
WebRTC needs engine-level handling (either properly tunneling UDP through
the proxy, or deliberately disabling non-proxied UDP) — a proxy on its own
does not cover it, and a fingerprint checker can verify a faked `srflx`
candidate against the STUN server's own request log either way.
