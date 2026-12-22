# JA4, TCP and HTTP/2: what your connection says before your code does

The author sent the same request from 13 clients (browsers, Patchright, Python,
Node.js, curl), directly and through two proxies, plus a real Android phone. A network
fingerprint shows which software is talking, not who the person is.

- JA4 summarises the TLS handshake. Changing the User-Agent does not change it.
- JA4 sorts the ciphers and extensions; JA3 keeps their order, so 23 Chrome
  connections gave 23 JA3 values but one JA4.
- Chrome on a Windows PC and on an Android phone has the same JA4. TLS says which
  browser, TCP says which system: Windows starts at TTL 128, the phone at 64.
- There is no single "Python JA4": it depends on the OpenSSL build.
- A SOCKS5 proxy does not change JA4 but replaces the TCP fingerprint completely, so
  "Chrome on Windows" arrives with the TCP packet of another system.
- A proxy also shows in timing: the gap between the TCP and TLS replies was a few
  milliseconds without a proxy and 150 to 350 with one.
- Patchright matches Chrome everywhere because it starts the real Chrome.
- tls-client copies the JA4 but by default keeps one extension order, while Chrome
  shuffles it; `random_tls_extension_order=True` fixes that.
- curl_cffi matches Chrome over TCP except one extra header, but differs in HTTP/3.
- A fingerprint alone is not suspicious; a contradiction is. A matching JA4 is not a
  pass. Antivirus programs, company gateways and VPNs can change it honestly.
- Limits: one PC, one phone, two proxies, one server.
