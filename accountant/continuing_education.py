from datetime import datetime
from playwright.sync_api import Playwright, sync_playwright
import sys
from pathlib import Path
from loguru import logger
from decouple import config
import time
import random


script_path = Path(__file__).parent
logger.info((script_path, Path(__file__)))
storage_state_path = script_path / "state/accountant_state.json"
logger.info(storage_state_path)


def run(playwright: Playwright) -> None:

    # 启动浏览器并创建上下文
    browser = playwright.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        headless=False,
    )

    # 检查 state.json 是否存在
    if storage_state_path.exists():
        # 如果 state.json 文件存在，加载存储状态
        context = browser.new_context(storage_state=storage_state_path)
        logger.warning(f"Loaded storage state from {storage_state_path}")
    else:
        context = browser.new_context()
        logger.error(f"No storage state file found")

    # 创建页面并执行后续操作
    page = context.new_page()
    page.goto(config("url"))  # type: ignore

    # input('login and press enter to continue ...')

    courses = page.locator(
        '//a[contains(text(), "进入学习") and not(./ancestor::tr//td[contains(text(), "100%")])]'
    )
    courses.last.wait_for()
    logger.info(f"Found {len(courses.all())} courses.")
    for course in courses.all():
        course.click()

        context.storage_state(path=storage_state_path)
        logger.info(f"Saved storage state to {storage_state_path}")

        sections = page.get_by_role("link", name="H5听课")
        sections.last.wait_for()
        for section in sections.all():
            row_locator = section.locator("xpath=ancestor::tr")
            logger.info(f"Found section: {row_locator}")
            logger.info(f"Found section inner text: {row_locator.inner_text()}")
            time_locator = row_locator.locator("td.td003 a")
            logger.info(f"Found time locator: {time_locator}")
            # logger.info(f"Found time locator's inner text: {time_locator.inner_text()}")
            first_time = time_locator.nth(-2).inner_text()
            last_time = time_locator.nth(-1).inner_text()
            logger.info(f"First time: {first_time}, Last time: {last_time}")
            # 将时间字符串转为 datetime 对象，使用 "%H:%M:%S" 格式
            first_time_obj = datetime.strptime(first_time, "%H:%M:%S")
            last_time_obj = datetime.strptime(last_time, "%H:%M:%S")
            # 计算时间差
            time_difference = first_time_obj - last_time_obj
            # 获取时间差的秒数
            time_difference_in_seconds = time_difference.total_seconds()
            logger.info(
                f"first time obj: {first_time_obj}, last time obj: {
                    last_time_obj}, 时间差：{time_difference}, 时间差的秒数：{time_difference_in_seconds} 秒"
            )

            if time_difference_in_seconds <= 0:
                continue

            with page.expect_popup() as page1_info:
                section.click()
            page1 = page1_info.value
            video_element = page1.wait_for_selector("video", state="visible")
            logger.info(f"Found video element: {video_element}")

            page1.evaluate(
                """
                video => {
                    video.play();
                    video.volume = 0.005;
                }
            """,
                video_element,
            )

            time.sleep(time_difference_in_seconds)
            try:
                page1.get_by_role("link", name="安全退出 如果您使用的不是IE").click()
            except Exception as e:
                logger.error(f"点击 '安全退出 如果您使用的不是IE' 时出错: {e}")
            time.sleep(random.uniform(3, 5))
            page1.once("dialog", lambda dialog: dialog.accept())
            page1.close()
            page1.once("dialog", lambda dialog: dialog.accept())
        page.go_back()

    input("end?")

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
