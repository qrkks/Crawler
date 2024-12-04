from playwright.sync_api import Playwright, sync_playwright
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))  # noqa
from _log.log_config import setup_logging
from decouple import config
import time
import random

logger = setup_logging(__name__)

script_path = Path(__file__).parent
logger.debug((script_path, Path(__file__)))
storage_state_path = script_path / "state/accountant_state.json"
logger.debug(storage_state_path)


def run(playwright: Playwright) -> None:

    # 启动浏览器并创建上下文
    browser = playwright.chromium.launch(
        executable_path=r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe', headless=False)

    # 检查 state.json 是否存在
    if storage_state_path.exists():
        # 如果 state.json 文件存在，加载存储状态
        context = browser.new_context(storage_state=storage_state_path)
        logger.debug(f"Loaded storage state from {storage_state_path}")
    else:
        context = browser.new_context()
        # context.storage_state(path="zhihuishu_state.json")
        logger.debug(
            f"No storage state file found")

    # 创建页面并执行后续操作
    page = context.new_page()
    page.goto(config('url'))

    time.sleep(5)
    # page.get_by_placeholder("身份证号").click()
    # page.get_by_placeholder("身份证号").fill("37098219811113003X")
    # page.get_by_placeholder("身份证号").press("Tab")
    # page.get_by_placeholder("姓名/密码").fill("程悦鹏")
    # page.get_by_placeholder("姓名/密码").press("Tab")
    # input('input check')
    # page.get_by_role("button", name="登录").click()
    courses = page.locator(
        '//a[contains(text(), "进入学习") and not(./ancestor::tr//td[contains(text(), "100.00%")])]')
    courses.last.wait_for()
    logger.debug(f"Found {len(courses.all())} courses.")
    for course in courses.all():
        course.click()

        context.storage_state(path=storage_state_path)
        logger.debug(f"Saved storage state to {storage_state_path}")

        sections = page.get_by_role("link", name="H5听课")
        sections.last.wait_for()
        for section in sections.all():
            with page.expect_popup() as page1_info:
                section.click()
            page1 = page1_info.value
            video_element = page1.wait_for_selector("video", state="visible")
            logger.debug(f"Found video's ElementHandle: {video_element}")

            page1.evaluate("""
                video => {
                    return new Promise(resolve => {
                        video.play();
                        video.onended = () => resolve();
                    });
                }
            """, video_element)

            # page1.once("dialog", lambda dialog: dialog.dismiss())
            page1.get_by_role("link", name="安全退出 如果您使用的不是IE").click()
            time.sleep(random.uniform(3, 5))
            page1.once("dialog", lambda dialog: dialog.dismiss())
            # page1.get_by_role("link", name="安全退出 如果您使用的不是IE").click()
            # page1.get_by_role("link", name="安全退出 如果您使用的不是IE").press("Enter")
            page1.close()
            page1.once("dialog", lambda dialog: dialog.dismiss())
        page.go_back()

    input('end?')

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
