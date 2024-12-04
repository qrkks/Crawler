from playwright.sync_api import Playwright, sync_playwright
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).parent.parent))  # noqa
from _log.log_config import setup_logging
from decouple import config
import time
import random

logger = setup_logging(__name__)

script_path = Path(__file__).parent
logger.debug((script_path, Path(__file__)))
storage_state_path = script_path / "state/zhihuishu_state.json"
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

    # time.sleep(5)

    page.locator("#flipLessoned img").click()

    context.storage_state(path=storage_state_path)
    logger.debug(f"Saved storage state to {storage_state_path}")

    # 定位所有包含 .zhihuishu-shipin 并且不包含 .zhihuishu-wancheng 的元素
    courses = page.locator(
        "//i[contains(@class, 'zhihuishu-shipin') and not(./ancestor::div[@class='file-item']//div[@class='file-rate']//i[contains(@class, 'zhihuishu-wancheng')])]")

    # 等待元素加载
    courses.last.wait_for()

    logger.debug(f"Found {len(courses.all())} courses without green check.")

    # 遍历没有绿色对号的课程元素并进行点击
    for idx, course in enumerate(courses.all()[1:]):
        logger.debug(f"Inspecting course: {course}")

        course.scroll_into_view_if_needed()
        time.sleep(random.uniform(3, 10))

        with page.expect_popup() as popup_info:
            course.click()
        logger.debug(f"Course {idx}/{len(courses.all())} clicked.")

        # 获取弹出的页面对象
        page1 = popup_info.value  # 这里获取到的是弹出页面对象

        # 查找页面上的视频元素
        video_element = page1.wait_for_selector(
            'video', state='visible')  # 等待 video 元素可见

        if video_element:
            logger.debug("Video element found. Playing video.")

            # 播放视频
            page1.evaluate("""
                video => {
                    return new Promise(resolve => {
                        video.play(); 
                        video.volume = 0.01;
                        video.onended = () => resolve();
                    });
                }
            """, video_element)

            # 视频播放完成后关闭弹窗
            logger.debug('Video playback finished, closing popup page.')
        else:
            logger.debug('No video element found.')

        time.sleep(random.uniform(1, 3))
        page1.close()

    input('end?')

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
