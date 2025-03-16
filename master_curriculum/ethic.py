from playwright.sync_api import Playwright, sync_playwright, expect
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _log.log_config import setup_logging
from decouple import config
import os
from pathlib import Path
import time
import random

logger = setup_logging(__name__)

script_path = Path(__file__).parent
logger.debug((script_path, Path(__file__)))
storage_state_path = script_path / "state/yuketang_state.json"
logger.debug(storage_state_path)


def run(playwright: Playwright) -> None:

    # 启动浏览器并创建上下文
    browser = playwright.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        headless=False,
    )
    # 检查 state.json 是否存在
    if os.path.exists(storage_state_path):
        # 如果 state.json 文件存在，加载存储状态
        context = browser.new_context(storage_state=storage_state_path)
        logger.debug(f"Loaded storage state from {storage_state_path}")
    else:
        # 如果 state.json 文件不存在，创建新的上下文并保存状态
        context = browser.new_context()
        context.storage_state(path="yuketang_state.json")
        logger.debug(
            f"No storage state file found, creating new context and saving state."
        )

    # 创建页面并执行后续操作
    page = context.new_page()
    page.goto(config("YUKETANG_URL"))  # type: ignore

    # 依次点击页面元素
    page.locator("li").filter(has_text="课程班级").locator("svg").click()
    page.get_by_role("tab", name="我听的课").click()
    page.get_by_role("heading", name="中医科研诚信与学术规范").click()
    page.locator("label").filter(has_text="课堂").click()
    page.locator("label").filter(has_text="线上学习").click()
    page.get_by_role("tab", name="学习内容").click()

    # 获取 iframe 中的内容框架
    frame = page.locator("iframe").content_frame
    logger.debug(f"frame: {frame}")

    elements = page.locator("iframe").content_frame.locator(".icon--shipin")
    elements.last.wait_for()
    # elements = page.locator("iframe").content_frame.locator("text=/第.*节/")
    logger.debug(f"element: {elements}")
    logger.debug(f"len(elements): {elements.count()}")
    for element in elements.all()[18:]:
        logger.debug(f"element: {element}")
        element.click()  # 点击元素

        time.sleep(8)
        # page.locator(".xt_video_player_play_btn").wait_for()
        page.locator(".xt_video_player_play_btn").click()

        # page.locator("xt-playbutton").wait_for()
        # page.locator("xt-playbutton").click()  # 点击播放按钮
        page.wait_for_selector(
            'span:has-text("已完成")', timeout=10000000
        )  # 等待“已完成”文本出现
        time.sleep(random.uniform(30, 60))
        page.go_back()  # 返回上一页
        page.wait_for_load_state("domcontentloaded")  # 等待返回的页面加载完成

    # 关闭浏览器
    input("Press Enter to exit...")
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
