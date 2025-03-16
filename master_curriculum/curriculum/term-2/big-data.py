import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))  

from playwright.sync_api import sync_playwright
from chaoxing import run

with sync_playwright() as playwright:
    run(playwright, "医学大数据分析", 0.1, 10)
