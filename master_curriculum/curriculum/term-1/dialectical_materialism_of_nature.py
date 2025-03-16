from playwright.sync_api import sync_playwright
from chaoxing import run


with sync_playwright() as playwright:
    run(playwright, "自然辩证法概论")
