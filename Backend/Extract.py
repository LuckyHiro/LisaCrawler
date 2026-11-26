import os
import re
from urllib.parse import urlparse, parse_qsl

import requests

from .Parser import safe_filename, slugify, unique_path

URL_RE = re.compile(r'https?://[^\s"\'<>\)\]}]+')
PATH_RE = re.compile(r'["\'`](/[^"\'`\s]{2,})["\'`]')

SECRET_PATTERNS = [
    ("AWS Access Key", r"AKIA[0-9A-Z]{16}"),
    ("Google API Key", r"AIza[0-9A-Za-z_\-]{35}"),
    ("JWT", r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    ("Private Key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("Slack Token", r"xox[baprs]-[0-9A-Za-z\-]{10,}"),
    ("GitHub Token", r"gh[pousr]_[0-9A-Za-z]{20,}"),
    ("Generic Secret", r"(?i)(api[_-]?key|apikey|secret|token|passwd|password|pwd)[\"'\s]*[:=][\"'\s]*[\"']([A-Za-z0-9_\-./+=]{8,})[\"']"),
]


def save_page_text(parser, url, text_dir):
    text_path = os.path.join(text_dir, slugify(url) + ".txt")
    with open(text_path, "w", encoding="utf-8") as f:
        f.write(f"Source: {url}\n\n")
        f.write(parser.page_text())
    print(f"Text saved: {text_path}")


def save_inline_scripts(parser, url, scripts_dir, page_slug):
    for i, script in enumerate(parser.scripts):
        script_path = os.path.join(scripts_dir, f"{page_slug}_script{i}.js")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(f"// Source: {url}\n")
            f.write(script)
        print(f"Script saved: {script_path}")


def save_external_scripts(session, parser, scripts_dir, downloaded_scripts):
    for js_url in parser.script_srcs:
        if js_url in downloaded_scripts:
            continue
        downloaded_scripts.add(js_url)
        try:
            js = session.get(js_url, timeout=15)
            js.raise_for_status()
        except requests.RequestException as e:
            print(f"  -> failed to fetch script {js_url}: {e}")
            continue
        filename = safe_filename(js_url, ".js")
        if "." not in filename:
            filename += ".js"
        out_path = unique_path(scripts_dir, filename)
        with open(out_path, "wb") as f:
            f.write(js.content)
        print(f"External script saved: {out_path}")


def save_forms(parser, url, forms_dir, page_slug):
    for i, form in enumerate(parser.forms):
        form_path = os.path.join(forms_dir, f"{page_slug}_form{i}.txt")
        with open(form_path, "w", encoding="utf-8") as f:
            f.write(f"Source: {url}\n")
            f.write(f"Action: {form['info']['action']}\n")
            f.write(f"Method: {form['info']['method']}\n\n")
            f.write("Fields:\n")
            for field in form["fields"]:
                if field["tag"] == "input":
                    f.write(f"  <input type=\"{field['type']}\" name=\"{field['name']}\" value=\"{field['value']}\">\n")
                elif field["tag"] == "textarea":
                    f.write(f"  <textarea name=\"{field['name']}\">{field['value']}</textarea>\n")
                else:
                    f.write(f"  <{field['tag']} name=\"{field['name']}\">\n")
        print(f"Form saved: {form_path}")


def save_images(session, parser, images_dir):
    image_count = 0
    for img_url in parser.images:
        if img_url.startswith("data:"):
            continue
        try:
            img = session.get(img_url, timeout=15)
            img.raise_for_status()
        except requests.RequestException:
            continue
        ext = os.path.splitext(urlparse(img_url).path)[1]
        if not ext:
            ctype = img.headers.get("Content-Type", "")
            ext = {"image/png": ".png", "image/jpeg": ".jpg",
                   "image/gif": ".gif", "image/webp": ".webp"}.get(ctype, ".img")
        filename = safe_filename(img_url) + (ext if "." not in safe_filename(img_url) else "")
        out_path = unique_path(images_dir, filename)
        with open(out_path, "wb") as f:
            f.write(img.content)
        image_count += 1
        print(f"  Image saved: {out_path}")
    return image_count


def harvest_text(text, found):
    found.update(URL_RE.findall(text))
    found.update(PATH_RE.findall(text))


def harvest_page(parser, found):
    found.update(parser.links)
    found.update(parser.frames)
    found.update(parser.script_srcs)
    for form in parser.forms:
        found.add(form["info"]["action"])
    for script in parser.scripts:
        harvest_text(script, found)


def harvest_js_files(directory, found):
    for filename in os.listdir(directory):
        if not filename.endswith(".js"):
            continue
        path = os.path.join(directory, filename)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                harvest_text(f.read(), found)
        except OSError:
            continue


def harvest_url_params(url, found):
    query = urlparse(url).query
    for name, _value in parse_qsl(query):
        found.add(name)


def harvest_page_params(parser, found):
    for url in parser.links + parser.frames + parser.script_srcs:
        harvest_url_params(url, found)
    for form in parser.forms:
        harvest_url_params(form["info"]["action"], found)
        for field in form["fields"]:
            if field.get("name"):
                found.add(field["name"])


def write_params(found, output_folder):
    if not found:
        print("No parameters found, skipping params.txt")
        return
    params_path = os.path.join(output_folder, "params.txt")
    with open(params_path, "w", encoding="utf-8") as f:
        for name in sorted(found):
            f.write(name + "\n")
    print(f"Parameters saved: {params_path} ({len(found)} found)")


def scan_js_secrets(directory):
    findings = []
    if not os.path.isdir(directory):
        return findings
    for filename in os.listdir(directory):
        if not filename.endswith(".js"):
            continue
        path = os.path.join(directory, filename)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError:
            continue
        for secret_type, pattern in SECRET_PATTERNS:
            for match in re.finditer(pattern, content):
                findings.append((filename, secret_type, match.group(0)[:120]))
    return findings


def write_secrets(findings, output_folder):
    if not findings:
        print("No secrets found, skipping secrets.txt")
        return
    secrets_path = os.path.join(output_folder, "secrets.txt")
    with open(secrets_path, "w", encoding="utf-8") as f:
        for filename, secret_type, match in findings:
            f.write(f"{filename}\t{secret_type}\t{match}\n")
    print(f"Secrets saved: {secrets_path} ({len(findings)} found)")


def write_endpoints(found, output_folder):
    if not found:
        print("No endpoints found, skipping endpoints.txt")
        return
    endpoints_path = os.path.join(output_folder, "endpoints.txt")
    with open(endpoints_path, "w", encoding="utf-8") as f:
        for endpoint in sorted(found):
            f.write(endpoint + "\n")
    print(f"Endpoints saved: {endpoints_path} ({len(found)} found)")
