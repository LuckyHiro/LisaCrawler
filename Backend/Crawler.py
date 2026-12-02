import os
import time
from urllib.parse import urlparse

import requests

from .Fingerprint import write_fingerprint
from .Parser import PageParser, slugify
from .Recon import gather_sitemap_urls, fetch_wayback_urls, probe_common_paths, fetch_crtsh_urls
from . import Extract
from .Nmap import run_nmap_scan


def page_is_sparse(parser):
    return (not parser.links and not parser.frames and not parser.images
            and not parser.scripts and not parser.script_srcs
            and not parser.forms and len(parser.page_text()) < 200)


def crawl(session, site, output_folder, delay, max_pages,
          extract_images, extract_scripts, extract_info, render_js=False,
          use_wayback=False, probe_paths=False, use_crtsh=False,
          screenshots=False, nmap_mode=None):
    images_dir = os.path.join(output_folder, "images")
    text_dir = os.path.join(output_folder, "text")
    scripts_dir = os.path.join(output_folder, "scripts")
    forms_dir = os.path.join(output_folder, "forms")
    fingerprints_dir = os.path.join(output_folder, "fingerprints")
    screenshots_dir = os.path.join(output_folder, "screenshots")
    for directory in (images_dir, text_dir, scripts_dir, forms_dir, fingerprints_dir):
        os.makedirs(directory, exist_ok=True)
    if screenshots:
        os.makedirs(screenshots_dir, exist_ok=True)

    if probe_paths:
        probe_common_paths(session, site, delay, output_folder)
    if use_crtsh:
        fetch_crtsh_urls(session, site, delay, output_folder)
    if nmap_mode:
        run_nmap_scan(site, output_folder, top_ports=(nmap_mode == "top"))

    site_host = urlparse(site).netloc
    seeds = gather_sitemap_urls(session, site, output_folder, delay)
    if use_wayback:
        seeds += fetch_wayback_urls(session, site, delay)
    queue = [site] + seeds
    visited = set()
    downloaded_scripts = set()
    endpoints = set()
    params = set()
    image_count = 0
    renderer = None
    if render_js or screenshots:
        from .Render import JSRenderer
        print("Headless Chrome enabled")
        renderer = JSRenderer()
    print(f"Starting crawl of {site} (max {max_pages} pages, {delay}s delay)")

    while queue and len(visited) < max_pages:
        url = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        print(f"[{len(visited)}/{max_pages}] Fetching {url}")

        try:
            response = session.get(url, timeout=15)
            response.raise_for_status()
        except requests.RequestException as e:
            print(f"  -> failed: {e}")
            continue

        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type:
            print(f"  -> skipping, not HTML ({content_type})")
            continue

        parser = PageParser(url)
        try:
            parser.feed(response.text)
        except Exception as e:
            print(f"  -> parse failed: {e}")
            continue

        if renderer and page_is_sparse(parser):
            print("  -> page looks JS-heavy, rendering with headless Chrome")
            rendered = renderer.render(url)
            if rendered:
                parser = PageParser(url)
                try:
                    parser.feed(rendered)
                except Exception as e:
                    print(f"  -> rendered parse failed: {e}")
                    continue

        print(f"  -> found {len(parser.links)} links, {len(parser.frames)} frames, {len(parser.images)} images, "
              f"{len(parser.scripts)} inline scripts, {len(parser.script_srcs)} external scripts, "
              f"{len(parser.forms)} forms")

        Extract.save_page_text(parser, url, text_dir)
        Extract.harvest_page(parser, endpoints)
        Extract.harvest_page_params(parser, params)
        page_slug = slugify(url)

        if extract_scripts:
            Extract.save_inline_scripts(parser, url, scripts_dir, page_slug)
            Extract.save_external_scripts(session, parser, scripts_dir, downloaded_scripts)

        Extract.save_forms(parser, url, forms_dir, page_slug)

        if extract_info:
            fp_path = os.path.join(fingerprints_dir, f"{page_slug}.txt")
            write_fingerprint(response, url, parser, fp_path)
            print(f"Fingerprint saved: {fp_path}")

        if extract_images:
            image_count += Extract.save_images(session, parser, images_dir)

        if screenshots and renderer:
            renderer.screenshot(url, os.path.join(screenshots_dir, page_slug + ".png"))

        new_links = 0
        for link in parser.links + parser.frames:
            parsed = urlparse(link)
            if parsed.netloc == site_host and link not in visited:
                queue.append(link.split("#")[0])
                new_links += 1
        if new_links:
            print(f"  -> queued {new_links} new link(s)")

        time.sleep(delay)

    Extract.harvest_js_files(scripts_dir, endpoints)
    Extract.write_secrets(Extract.scan_js_secrets(scripts_dir), output_folder)
    for endpoint in endpoints:
        Extract.harvest_url_params(endpoint, params)
    Extract.write_endpoints(endpoints, output_folder)
    Extract.write_params(params, output_folder)

    if renderer:
        renderer.close()

    print(f"Done! Crawled {len(visited)} pages, downloaded {image_count} images.")
