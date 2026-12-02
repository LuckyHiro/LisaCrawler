import os

import requests

from Backend.Crawler import crawl

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"}


def main():
    art_path = os.path.join(os.path.dirname(__file__), "Backend", "CrawlerArt.txt")
    if os.path.exists(art_path):
        with open(art_path, "r", encoding="utf-8") as f:
            print(f.read())

    site = input("Enter the target site URL: ").strip().strip("\"'")
    if not site.startswith(("http://", "https://")):
        site = "http://" + site
    output_folder = input("Enter the output folder: ").strip().strip("\"'")

    custom_headers = {}
    use_default = input("Use default headers? [Y/n]: ").strip().lower()
    if use_default == "n":
        header_types = ["User-Agent", "Accept", "Accept-Language",
                        "Accept-Encoding", "Referer", "Cookie"]
        print("Header types:")
        for i, name in enumerate(header_types, 1):
            print(f"  {i}: {name}")
        while True:
            choice = input("Header number (0 to finish): ").strip()
            if choice == "0" or choice == "":
                break
            try:
                idx = int(choice) - 1
            except ValueError:
                print("Invalid choice")
                continue
            if not 0 <= idx < len(header_types):
                print("Invalid choice")
                continue
            value = input(f"Value for {header_types[idx]}: ").strip()
            custom_headers[header_types[idx]] = value

    def ask_yes_no(prompt, default="y"):
        answer = input(f"{prompt} [{'Y/n' if default == 'y' else 'y/N'}]: ").strip().lower()
        return answer != "n" if default == "y" else answer == "y"

    extract_images = ask_yes_no("Extract Images?")
    extract_scripts = ask_yes_no("Extract Site Scripts?")
    extract_info = ask_yes_no("Extract Site Info?")
    render_js = ask_yes_no("Render JS-heavy pages with headless Chrome?", default="n")
    use_wayback = ask_yes_no("Include Wayback Machine URLs?", default="n")
    probe_paths = ask_yes_no("Probe common sensitive paths?", default="n")
    use_crtsh = ask_yes_no("Enumerate subdomains via crt.sh?", default="n")
    screenshots = ask_yes_no("Capture screenshots per page?", default="n")
    nmap_mode = None
    if ask_yes_no("Run nmap port scan?", default="n"):
        print("  1: Full -sV scan (all ports, slow)")
        print("  2: Top 1000 ports (faster)")
        nmap_choice = input("Nmap mode [1/2]: ").strip()
        nmap_mode = "full" if nmap_choice == "1" else "top"
    import_cookies = ask_yes_no("Import cookies for authenticated crawling?", default="n")
    cookie_str = ""
    if import_cookies:
        cookie_str = input("Paste cookie string (name=value; name2=value2): ").strip()

    delay = input("Delay between requests in seconds [0.2]: ").strip() or "0.2"
    delay = float(delay)
    max_pages = input("Max pages to crawl [50]: ").strip() or "50"
    max_pages = int(max_pages)

    headers = dict(custom_headers) if custom_headers else dict(HEADERS)
    if cookie_str:
        headers["Cookie"] = cookie_str

    session = requests.Session()
    session.headers.update(headers)

    crawl(session, site, output_folder, delay, max_pages,
          extract_images, extract_scripts, extract_info, render_js,
          use_wayback, probe_paths, use_crtsh, screenshots, nmap_mode)


if __name__ == "__main__":
    main()
