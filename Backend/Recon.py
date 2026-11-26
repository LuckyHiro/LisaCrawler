import os
import re
import time
from urllib.parse import urlparse

import requests

from .Parser import safe_filename


def fetch_url(session, url):
    try:
        response = session.get(url, timeout=15)
        response.raise_for_status()
        return response
    except requests.RequestException:
        return None


def extract_locs(xml_text):
    return re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml_text)


def gather_sitemap_urls(session, site, output_folder, delay):
    parsed = urlparse(site)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    seeds = []
    sitemap_urls = []

    print(f"Checking for robots.txt at {origin}/robots.txt")
    robots = fetch_url(session, origin + "/robots.txt")
    time.sleep(delay)
    if robots is not None:
        robots_path = os.path.join(output_folder, "robots.txt")
        with open(robots_path, "w", encoding="utf-8") as f:
            f.write(robots.text)
        print(f"Saved: {robots_path}")
        sitemap_urls += re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots.text)
        if sitemap_urls:
            print(f"Found {len(sitemap_urls)} sitemap URL(s) in robots.txt")
    else:
        print("No robots.txt found")

    if not sitemap_urls:
        sitemap_urls.append(origin + "/sitemap.xml")
        print(f"No sitemaps in robots.txt, trying {origin}/sitemap.xml")

    sitemaps_dir = os.path.join(output_folder, "sitemaps")
    os.makedirs(sitemaps_dir, exist_ok=True)

    seen_sitemaps = set()
    sitemap_queue = list(sitemap_urls)
    while sitemap_queue:
        sm_url = sitemap_queue.pop(0)
        if sm_url in seen_sitemaps:
            continue
        seen_sitemaps.add(sm_url)
        print(f"Fetching sitemap: {sm_url}")

        resp = fetch_url(session, sm_url)
        time.sleep(delay)
        if resp is None or "<" not in resp.text[:200]:
            print(f"  -> not a valid sitemap, skipping")
            continue

        filename = safe_filename(sm_url, ".xml")
        if "." not in filename:
            filename += ".xml"
        out_path = os.path.join(sitemaps_dir, filename)
        counter = 1
        while os.path.exists(out_path):
            out_path = os.path.join(sitemaps_dir, f"{counter}_{filename}")
            counter += 1
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(resp.text)
        print(f"Saved: {out_path}")

        for loc in extract_locs(resp.text):
            if ".xml" in urlparse(loc).path:
                sitemap_queue.append(loc)
            elif urlparse(loc).netloc == parsed.netloc:
                seeds.append(loc)

    print(f"Sitemaps yielded {len(seeds)} page URL(s) to crawl")
    return seeds


COMMON_PATHS = [
    "/.git/HEAD",
    "/.env",
    "/.svn/entries",
    "/server-status",
    "/server-info",
    "/phpinfo.php",
    "/config.php~",
    "/backup.zip",
    "/api",
    "/swagger",
    "/.well-known/security.txt",
]


def fetch_crtsh_urls(session, site, delay, output_folder, max_subdomains=200):
    import ipaddress

    parsed = urlparse(site)
    host = parsed.netloc.split(":")[0]
    try:
        ipaddress.ip_address(host)
        print("crt.sh skipped: target is an IP address")
        return
    except ValueError:
        pass

    cdx_url = f"https://crt.sh/?q=%.{host}&output=json"
    print(f"Querying crt.sh for subdomains of {host}")
    resp = fetch_url(session, cdx_url)
    time.sleep(delay)
    if resp is None:
        print("  -> crt.sh request failed")
        return
    try:
        rows = resp.json()
    except ValueError:
        print("  -> crt.sh returned non-JSON response")
        return

    names = set()
    for row in rows:
        for field in ("name_value", "common_name"):
            for name in (row.get(field) or "").split("\n"):
                name = name.strip().lower().lstrip("*.").rstrip(".")
                if name.endswith(host) and name != host:
                    names.add(name)
    names = sorted(names)[:max_subdomains]
    print(f"crt.sh found {len(names)} unique subdomain(s)")

    working = []
    for name in names:
        url = None
        for scheme in ("https", "http"):
            candidate = f"{scheme}://{name}"
            try:
                probe = session.get(candidate, timeout=5, allow_redirects=True)
                url = candidate
                break
            except requests.RequestException:
                continue
        time.sleep(delay)
        if url:
            working.append(url)
            print(f"  {url} -> alive")

    if working:
        os.makedirs(output_folder, exist_ok=True)
        out_path = os.path.join(output_folder, "CRTURLS.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            for url in working:
                f.write(url + "\n")
        print(f"Working subdomains saved: {out_path} ({len(working)} found)")
    else:
        print("No working subdomains found")


def probe_common_paths(session, site, delay, output_folder):
    parsed = urlparse(site)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    hits = []
    print("Probing common sensitive paths")
    for path in COMMON_PATHS:
        try:
            resp = session.get(origin + path, timeout=15)
        except requests.RequestException:
            continue
        time.sleep(delay)
        if resp.status_code == 404:
            continue
        ctype = resp.headers.get("Content-Type", "")
        hits.append((path, resp.status_code, ctype, len(resp.content)))
        print(f"  {path} -> {resp.status_code} {ctype}")
    if hits:
        out_path = os.path.join(output_folder, "common_paths.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            for path, status, ctype, size in hits:
                f.write(f"{path}\t{status}\t{ctype}\t{size} bytes\n")
        print(f"Common path hits saved: {out_path} ({len(hits)} found)")
    else:
        print("No interesting common paths found")


def fetch_wayback_urls(session, site, delay, max_urls=1000):
    parsed = urlparse(site)
    host = parsed.netloc
    cdx_url = ("https://web.archive.org/cdx/search/cdx"
               f"?url={host}/*&output=json&fl=original,statuscode"
               "&filter=statuscode:200&collapse=urlkey")
    print(f"Querying Wayback Machine CDX for {host}")
    resp = fetch_url(session, cdx_url)
    time.sleep(delay)
    if resp is None:
        print("  -> Wayback Machine request failed")
        return []
    try:
        rows = resp.json()
    except ValueError:
        print("  -> Wayback Machine returned non-JSON response")
        return []
    urls = []
    for row in rows[1:]:
        url = row[0]
        if urlparse(url).netloc == host and url.startswith(("http://", "https://")):
            urls.append(url)
    urls = urls[:max_urls]
    print(f"Wayback Machine yielded {len(urls)} historical URL(s)")
    return urls
