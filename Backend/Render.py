import time


class JSRenderer:
    def __init__(self):
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1280,2000")
        options.add_argument("--disable-dev-shm-usage")
        self.driver = webdriver.Chrome(options=options)

    def render(self, url, wait=3):
        try:
            self.driver.get(url)
            time.sleep(wait)
            return self.driver.page_source
        except Exception as e:
            print(f"  -> render failed: {e}")
            return None

    def screenshot(self, url, path, wait=2):
        try:
            self.driver.get(url)
            time.sleep(wait)
            self.driver.save_screenshot(path)
            print(f"  Screenshot saved: {path}")
        except Exception as e:
            print(f"  -> screenshot failed: {e}")

    def close(self):
        try:
            self.driver.quit()
        except Exception:
            pass
