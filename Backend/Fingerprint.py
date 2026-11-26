SECURITY_HEADERS = [
    "Content-Security-Policy",
    "X-Frame-Options",
    "X-Content-Type-Options",
    "Strict-Transport-Security",
    "Referrer-Policy",
    "Permissions-Policy",
]


def write_fingerprint(response, url, parser, path):
    lines = [
        f"URL: {url}",
        f"Status: {response.status_code}",
        f"Content-Type: {response.headers.get('Content-Type', 'unknown')}",
        "",
        "Server Headers:",
    ]
    for key in ("Server", "X-Powered-By", "Via", "X-Drupal-Cache"):
        if key in response.headers:
            lines.append(f"  {key}: {response.headers[key]}")

    if parser.generator:
        lines.append(f"  Generator (meta): {parser.generator}")

    lines.append("")
    lines.append("Cookies:")
    if response.cookies:
        for cookie in response.cookies:
            flags = []
            if cookie.secure:
                flags.append("Secure")
            if cookie.has_nonstandard_attr("HttpOnly") or getattr(cookie, "_rest", {}).get("HttpOnly"):
                flags.append("HttpOnly")
            if cookie.has_nonstandard_attr("SameSite") or "samesite" in getattr(cookie, "_rest", {}):
                flags.append(f"SameSite={getattr(cookie, '_rest', {}).get('SameSite', '')}")
            lines.append(
                f"  {cookie.name}={cookie.value} (domain={cookie.domain}, path={cookie.path}"
                + (f", flags=[{', '.join(flags)}]" if flags else "")
                + ")"
            )
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("Security Headers:")
    for header in SECURITY_HEADERS:
        if header in response.headers:
            lines.append(f"  {header}: {response.headers[header]}")
        else:
            lines.append(f"  {header}: MISSING")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
