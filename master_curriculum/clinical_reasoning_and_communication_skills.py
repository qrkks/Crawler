from playwright.sync_api import sync_playwright
from chaoxing import run


with sync_playwright() as playwright:
    run(playwright, subject="临床思维与沟通技巧", volume=1)
