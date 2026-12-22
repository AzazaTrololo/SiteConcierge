# What your SOCKS5 proxy doesn't carry: UDP, QUIC and WebRTC

Measured with stock Chromium 156 and Firefox 151 behind a mobile and a
residential SOCKS5 proxy, with the author's own STUN and DNS servers.

- SOCKS5 can carry UDP, but only if the client sends UDP ASSOCIATE. The browsers
  never did: 0 requests in about 160 proxied connections.
- With default settings WebRTC leaks the real IP: the STUN request goes over UDP
  directly, around the proxy, and the page reads the public address from the
  `srflx` ICE candidate. Local addresses stay hidden behind mDNS `.local` names.
- To stop the leak: Chromium's
  `--webrtc-ip-handling-policy=disable_non_proxied_udp` or Firefox's
  `media.peerconnection.ice.proxy_only`. Both gave zero candidates, so WebRTC
  needs a TURN relay over TCP to connect, and having no candidates is itself a
  visible state.
- QUIC/HTTP-3 is not used behind the proxy: pages stay on HTTP/2.
- DNS leaks separately: the proxy resolves the page's names, but WebRTC host names
  are looked up by the home resolver, 10 of 10 runs. The Chromium flag stops this for
  STUN and TURN names, not for a host name in a remote candidate. The real fix belongs
  in the browser engine.
- The proxies would not have helped: one never answered UDP ASSOCIATE, the other
  forwarded UDP only to some destinations.
