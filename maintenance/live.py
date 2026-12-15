"""Protected lab only. Emit fixed labels, never page content, usernames or WebDriver exceptions."""
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import urlopen
import uuid

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait


def run():
    results = Path(os.environ["LIVE_RESULTS"])
    results.write_text("START browser Graph session\n")
    expected = str(uuid.UUID(os.environ["LAB_USER_ID"]))
    app_env = {key: os.environ[key] for key in ("PATH", "TENANT_ID", "CLIENT_ID", "CLIENT_SECRET")}
    base = "http://localhost:3000"
    app_env.update(PORT="3000", CLOUD_INSTANCE="https://login.microsoftonline.com/",
                   GRAPH_API_ENDPOINT="https://graph.microsoft.com/", REDIRECT_URI=base + "/auth/redirect",
                   POST_LOGOUT_REDIRECT_URI=base, EXPRESS_SESSION_SECRET=os.urandom(32).hex(), NODE_ENV="production")
    stage = "start sample"
    browser = None
    app = subprocess.Popen(["node", "bin/www"], cwd=sys.argv[1], env=app_env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            if app.poll() is not None:
                raise RuntimeError()
            try:
                with urlopen(base, timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError()
        stage = "browser sign-in"
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")
        browser = webdriver.Chrome(options=options, service=Service(executable_path=os.environ["CHROME_DRIVER"]))
        wait = WebDriverWait(browser, 45)
        browser.get(base + "/auth/signin")

        def enter(name, value):
            field = wait.until(lambda d: next((e for e in d.find_elements(By.NAME, name) if e.is_displayed()), False))
            if urlsplit(browser.current_url).netloc != "login.microsoftonline.com" or not browser.current_url.startswith("https://"):
                raise RuntimeError()
            field.send_keys(value)
            browser.find_element(By.CSS_SELECTOR, "input[type=submit]").click()

        enter("loginfmt", os.environ["LAB_USERNAME"])
        enter("passwd", os.environ["LAB_PASSWORD"])
        def signed_in(driver):
            if driver.current_url == base + "/":
                return driver.find_elements(By.CSS_SELECTOR, "a[href='/auth/acquireToken']")
            if urlsplit(driver.current_url).netloc == "login.microsoftonline.com":
                for no in driver.find_elements(By.ID, "idBtn_Back"):
                    if no.is_displayed():
                        no.click()
                        break
            return False

        wait.until(signed_in)[0].click()
        stage = "delegated Graph profile"
        wait.until(lambda d: d.current_url == base + "/users/profile")
        rows = browser.find_elements(By.CSS_SELECTOR, "table tr")
        profile = dict([cell.text for cell in row.find_elements(By.TAG_NAME, "td")] for row in rows)
        if profile.get("id") != expected:
            raise RuntimeError()
        results.write_text("PASS browser sign-in, callback and Graph /me matched lab user\n")
    except Exception:
        results.write_text("FAIL " + stage + "\n")
        raise SystemExit(1) from None
    finally:
        try:
            if browser:
                browser.quit()
        finally:
            app.terminate()
            app.wait(timeout=10)


if __name__ == "__main__":
    run()
