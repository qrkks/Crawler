from playwright.sync_api import Playwright, sync_playwright, expect
import re
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).parent.parent))  # noqa
from _log.log_config import setup_logging
from decouple import config

logger = setup_logging(__name__)

logger.debug(config('test'))


def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto(config('test'))

    # 等待搜索框加载完成并进行操作
    page.locator("#kw").click()
    page.locator("#kw").fill("playwright")

    # 等待按钮加载并点击
    button = page.get_by_role("button", name="百度一下")
    button.click()

    # 等待 <h3> 元素加载完成
    # page.wait_for_selector("h3")

    # 获取所有的 <h3> 元素
    h3_elements = page.locator("h3")

    # 等待 <h3> 元素加载完成，直到至少有一个元素可见
    h3_elements.last.wait_for()
    logger.debug(h3_elements)

    # 获取匹配元素的数量
    count = h3_elements.count()
    logger.debug(f"Found {count} <h3> elements.")

    # 遍历所有匹配的 <h3> 元素，打印它们的文本内容
    for index in range(count):
        element = h3_elements.nth(index)  # 获取第 index 个 <h3> 元素
        text = element.inner_text()  # 获取该元素的文本内容
        logger.debug(f"<h3> Element {index + 1}: {text}")

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
