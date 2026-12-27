import os
import random
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from decouple import config
from loguru import logger
from playwright.sync_api import BrowserContext, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from wakepy import keep

script_path = Path(__file__).parent
logger.info((script_path, Path(__file__)))
storage_state_path = script_path / "state/accountant_state.json"
logger.info(storage_state_path)


def copy_bookmarks_from_original_chrome(user_data_dir: Path) -> None:
    """从原来的 Chrome 用户数据目录复制书签"""
    original_chrome_data = Path(
        os.getenv("LOCALAPPDATA", ""), "Google", "Chrome", "User Data", "Default"
    )
    original_bookmarks = original_chrome_data / "Bookmarks"

    if not original_bookmarks.exists():
        logger.warning(f"未找到原始书签文件: {original_bookmarks}")
        return

    # 确保目标目录存在
    target_default_dir = user_data_dir / "Default"
    target_default_dir.mkdir(parents=True, exist_ok=True)
    target_bookmarks = target_default_dir / "Bookmarks"

    try:
        # 直接复制书签文件（覆盖已存在的）
        shutil.copy2(original_bookmarks, target_bookmarks)
        logger.info(f"已从原始 Chrome 复制书签到: {target_bookmarks}")
    except OSError as e:
        logger.error(f"复制书签时出错: {e}")


def run(playwright: Playwright) -> None:
    # 使用脚本目录下的独立用户数据目录，避免与正在运行的 Chrome 冲突
    # 这样仍然可以保存密码和设置，但不会影响你正在使用的 Chrome
    user_data_dir = script_path / "chrome_user_data"
    user_data_dir.mkdir(exist_ok=True)
    logger.info(f"Using isolated Chrome user data directory: {user_data_dir}")

    executable_path = None
    channel = None
    if sys.platform == "win32":
        copy_bookmarks_from_original_chrome(user_data_dir)
        chrome_path = Path(
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
        )
        if chrome_path.is_file():
            executable_path = chrome_path
        else:
            channel = "chrome"
    elif sys.platform == "linux":
        chrome_path = shutil.which("google-chrome")
        if chrome_path:
            executable_path = Path(chrome_path)

    # 使用 launch_persistent_context 创建独立的浏览器环境
    # 这样可以使用已保存的密码、书签、扩展等，且不会与正在运行的 Chrome 冲突
    try:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            executable_path=executable_path,
            channel=channel,
            headless=False,
        )
        logger.info(
            "Browser launched successfully - passwords and settings will be saved here"
        )
    except Exception as e:
        logger.error(f"Failed to launch browser: {e}")
        raise

    try:
        with keep.presenting(methods_priority=["org.gnome.SessionManager"]) as mode:
            if mode.active_method:
                logger.info("已启用临时保持唤醒（{}）", mode.active_method.name)
            learn_courses(context)

        input("end?")
    finally:
        context.close()


def learn_courses(context: BrowserContext) -> None:
    storage_state_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建页面并执行后续操作
    page = context.new_page()
    page.goto(config("url"))  # type: ignore

    # 等待用户登录成功，不设置超时
    logger.info("等待用户登录...")
    logger.info("请在浏览器中完成登录，登录成功后脚本将自动继续...")
    try:
        # 等待"进入学习"链接出现，表示已登录成功
        # timeout 设置为一个非常大的值，实现无限等待
        page.wait_for_selector(
            '//a[contains(text(), "进入学习")]',
            timeout=999999999,  # 约31年，实际等同于无限等待
        )
        logger.info("检测到登录成功，继续执行...")
    except PlaywrightError as e:
        logger.error(f"等待登录时出错: {e}")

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
                    last_time_obj
                }, 时间差：{time_difference}, 时间差的秒数：{
                    time_difference_in_seconds
                } 秒"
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
                    video.volume = 0.0;
                }
            """,
                video_element,
            )

            time.sleep(time_difference_in_seconds)
            try:
                page1.get_by_role("link", name="安全退出 如果您使用的不是IE").click()
            except PlaywrightError as e:
                logger.error(f"点击 '安全退出 如果您使用的不是IE' 时出错: {e}")
            time.sleep(random.uniform(3, 5))
            page1.once("dialog", lambda dialog: dialog.accept())
            page1.close()
            page1.once("dialog", lambda dialog: dialog.accept())
        page.go_back()

if __name__ == "__main__":
    with sync_playwright() as playwright:
        run(playwright)
