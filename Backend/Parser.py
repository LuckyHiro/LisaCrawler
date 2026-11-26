import os
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse


class PageParser(HTMLParser):
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.text_parts = []
        self.images = []
        self.links = []
        self.scripts = []
        self.script_srcs = []
        self.forms = []
        self.frames = []
        self.generator = ""
        self._skip_depth = 0
        self._in_script = False
        self._script_buf = []
        self._in_form = False
        self._form = None
        self._form_fields = []
        self._in_textarea = False
        self._textarea_name = None
        self._textarea_buf = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("style", "noscript"):
            self._skip_depth += 1
        elif tag == "script":
            src = attrs.get("src")
            if src:
                self.script_srcs.append(urljoin(self.base_url, src))
            else:
                self._in_script = True
                self._script_buf = []
        elif tag == "meta":
            name = (attrs.get("name") or "").lower()
            if name == "generator" and not self.generator:
                self.generator = attrs.get("content") or ""
        elif tag == "form" and not self._in_form:
            self._in_form = True
            self._form = {
                "action": urljoin(self.base_url, attrs.get("action") or self.base_url),
                "method": (attrs.get("method") or "get").upper(),
            }
            self._form_fields = []
        elif tag == "input" and self._in_form:
            self._form_fields.append({
                "tag": "input",
                "type": (attrs.get("type") or "text").lower(),
                "name": attrs.get("name") or "",
                "value": attrs.get("value") or "",
            })
        elif tag == "textarea" and self._in_form:
            self._in_textarea = True
            self._textarea_name = attrs.get("name") or ""
            self._textarea_buf = []
        elif tag == "select" and self._in_form:
            self._form_fields.append({
                "tag": "select",
                "name": attrs.get("name") or "",
            })
        elif tag == "img":
            src = attrs.get("src") or attrs.get("data-src")
            if src:
                self.images.append(urljoin(self.base_url, src))
        elif tag in ("frame", "iframe"):
            src = attrs.get("src")
            if src:
                self.frames.append(urljoin(self.base_url, src))
        elif tag == "a":
            href = attrs.get("href")
            if href:
                self.links.append(urljoin(self.base_url, href))

    def handle_endtag(self, tag):
        if tag in ("style", "noscript") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag == "script" and self._in_script:
            self._in_script = False
            content = "".join(self._script_buf).strip()
            if content:
                self.scripts.append(content)
            self._script_buf = []
        elif tag == "textarea" and self._in_textarea:
            self._in_textarea = False
            self._form_fields.append({
                "tag": "textarea",
                "name": self._textarea_name,
                "value": "".join(self._textarea_buf).strip(),
            })
            self._textarea_buf = []
        elif tag == "form" and self._in_form:
            self._in_form = False
            self.forms.append({"info": self._form, "fields": self._form_fields})
            self._form = None
            self._form_fields = []

    def handle_data(self, data):
        if self._in_script:
            self._script_buf.append(data)
        elif self._in_textarea:
            self._textarea_buf.append(data)
        elif self._skip_depth == 0:
            text = data.strip()
            if text:
                self.text_parts.append(text)

    def page_text(self):
        return "\n".join(self.text_parts)


def slugify(url):
    path = urlparse(url).path.strip("/")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_")
    return slug or "index"


def safe_filename(url, default_ext=""):
    name = os.path.basename(urlparse(url).path)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if "." not in name and default_ext:
        name += default_ext
    return name or "file"


def unique_path(directory, filename):
    out_path = os.path.join(directory, filename)
    counter = 1
    while os.path.exists(out_path):
        out_path = os.path.join(directory, f"{counter}_{filename}")
        counter += 1
    return out_path
