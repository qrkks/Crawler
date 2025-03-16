from playwright.sync_api import sync_playwright
from chaoxing import run


with sync_playwright() as playwright:
    run(playwright, "医学大数据分析")
