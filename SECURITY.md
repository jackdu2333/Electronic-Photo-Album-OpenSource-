# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 3.x     | Yes       |
| < 3.0   | No        |

## Reporting a Vulnerability

Please report security issues by opening a **private security advisory** on GitHub:

<https://github.com/jackdu2333/Electronic-Photo-Album-OpenSource-/security/advisories/new>

Do **not** publicly disclose vulnerabilities involving authentication bypass, file access, path traversal, or private photo exposure before a fix is available.

## What to Include

- A description of the vulnerability and its potential impact
- Steps to reproduce or proof-of-concept (if possible)
- Any suggested fix or mitigation

## Response Timeline

We aim to acknowledge reports within 48 hours and provide a fix within 7 days for critical issues.

## Deployment Security Boundary

### Cleartext HTTP is a home-network trade-off, not a default

This app serves private family photos and sends the login password in the HTTP request itself
(the login form posts `username` / `password`; HTTP Basic auth is also accepted). On plain HTTP
those credentials and every photo travel unencrypted, so anyone on the same network can read them.

- **Home LAN only**: running over plain HTTP is an accepted trade-off for a trusted home network
  and for devices (some TVs, older Android WebViews) that cannot easily use HTTPS.
- **Public internet or an untrusted network: HTTPS is required.** Put the app behind a reverse
  proxy (Nginx, Caddy, or a panel such as BaoTa) that terminates TLS, and do not expose the
  app port (`5000`) directly.
- Set `SESSION_COOKIE_SECURE=true` once the site is served over HTTPS so the session cookie is
  never sent over a plain connection.

### Android client

The Android client sets `usesCleartextTraffic="true"` so it can reach a home server over HTTP.
The WebView is only ever pointed at the configured server address; it loads no local files
(`allowFileAccess` is disabled), and certificate errors are rejected rather than bypassed.
Treat the server address you enter as trusted configuration.

### What is not protected

There is no per-user account model or encryption at rest: anyone who can log in can see every
photo, and anyone with read access to the data directory can read the database and image files.
Protect the host and the data directory accordingly.
