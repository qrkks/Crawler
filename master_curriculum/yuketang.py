from playwright.sync_api import Playwright, sync_playwright, expect
from _log.log_config import setup_logging
from decouple import config
from pathlib import Path
import time
import random
from loguru import logger
from typing import cast

def run(playwright: Playwright, course_name: str) -> None:
    """
    自动播放雨课堂视频
    
    Args:
        playwright: Playwright 实例
        course_name: 课程名称
    """
    # 启动浏览器并创建上下文
    browser = playwright.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        headless=False,
    )

    script_path = Path(__file__).parent
    storage_state_path = script_path / "state/yuketang_state.json"
    logger.debug(f"Storage state path: {storage_state_path}")

    try:
        # 检查 state.json 是否存在
        if storage_state_path.exists():
            context = browser.new_context(storage_state=storage_state_path)
            logger.debug(f"Loaded storage state from {storage_state_path}")
        else:
            context = browser.new_context()
            storage_state_path.parent.mkdir(parents=True, exist_ok=True)
            context.storage_state(path=storage_state_path)
            logger.debug(f"Created new context and saving state to {storage_state_path}")

        page = context.new_page()
        url = cast(str, config("YUKETANG_URL"))
        page.goto(url)

        # 导航到课程
        page.locator("li").filter(has_text="课程班级").locator("svg").click()
        page.get_by_role("tab", name="我听的课").click()
        page.get_by_role("heading", name=course_name).click()
        page.locator("label").filter(has_text="课堂").click()
        page.locator("label").filter(has_text="线上学习").click()
        page.get_by_role("tab", name="学习内容").click()

        # 获取视频列表
        frame = page.locator("iframe").content_frame
        elements = frame.locator(".icon--shipin")
        elements.last.wait_for()
        total_videos = elements.count()
        logger.info(f"找到 {total_videos} 个视频")

        # 遍历播放视频
        for i, element in enumerate(elements.all()):
            logger.info(f"正在播放第 {i+1}/{total_videos} 个视频")
            element.click()

            # 等待视频加载并播放
            time.sleep(8)
            play_button = page.locator(".xt_video_player_play_btn")
            play_button.click()

            # 等待视频播放完成
            logger.info("等待视频播放完成...")
            page.wait_for_selector('span:has-text("已完成")', timeout=10000000)
            
            # 随机等待一段时间
            wait_time = random.uniform(30, 60)
            logger.info(f"视频播放完成，等待 {wait_time:.1f} 秒后继续...")
            time.sleep(wait_time)
            
            # 返回列表页
            page.go_back()
            page.wait_for_load_state("domcontentloaded")

        logger.info("所有视频播放完成！")

    except Exception as e:
        logger.error(f"发生错误: {str(e)}")
        raise
    finally:
        # 保存最新的登录状态
        context.storage_state(path=storage_state_path)
        input("按回车键退出...")
        context.close()
        browser.close() 