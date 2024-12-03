from playwright.sync_api import Playwright, sync_playwright, expect
from log.log_config import setup_logging
from decouple import config
import os
from pathlib import Path
import time
import random

logger = setup_logging(__name__)

script_path = Path(__file__).parent
logger.debug((script_path, Path(__file__)))
storage_state_path = script_path /  "state/zhihuishu_state.json"
logger.debug(storage_state_path)


def run(playwright: Playwright) -> None:

    # 启动浏览器并创建上下文
    browser = playwright.chromium.launch(
        executable_path=r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe', headless=False)

    # 检查 state.json 是否存在
    if os.path.exists(storage_state_path):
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
    page.goto(config('ZHIHUISHU_URL'))

    # # 尝试点击 "我的学堂"
    # try:
    #     page.get_by_role("link", name="我的学堂").click()
    #     logger.info("成功点击 '我的学堂' 链接")
    # except Exception as e:
    #     logger.error(f"点击 '我的学堂' 时出错: {e}")
    #     # 如果点击失败，继续执行后续操作
    #     logger.info("继续执行后续操作")
    # # page.get_by_text("同等学力新时代中国特色社会主义理论与实践2024秋冬同等学力", exact=True).click()

    time.sleep(5)
    context.storage_state(path=storage_state_path)
    logger.debug(f"Saved storage state to {storage_state_path}")

    page.locator("#flipLessoned img").click()

    # courses = page.locator(".file-ico > .iconfont")
    # 定位所有包含 .zhihuishu-shipin 的元素
    courses = page.locator("//i[contains(@class, 'zhihuishu-shipin') and not(./ancestor::div[@class='file-item']//div[@class='file-rate']//i[contains(@class, 'zhihuishu-wancheng')])]")
    # courses = page.locator(".file-item .file-ico .iconfont.zhihuishu-shipin:not(+ .file-rate .iconfont.zhihuishu-wancheng)")

    # 等待元素加载
    courses.last.wait_for()

    logger.debug(f"Found {len(courses.all())} courses without green check.")

    # 遍历没有绿色对号的课程元素并进行点击
    for course in courses.all()[1:]:
        logger.debug(f"Inspecting course: {course}")

        # 执行点击
        course.click()
        logger.debug("Course clicked.")
        time.sleep(3600)





    # with page.expect_popup() as page1_info:
    #     page.locator(".file-ico > .iconfont").first.click()

    input('end?')
    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
