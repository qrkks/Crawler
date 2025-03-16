from playwright.sync_api import Playwright, sync_playwright
from pathlib import Path
from loguru import logger
from decouple import config
from typing import cast
import time
import random

def run(playwright: Playwright, volume: float = 0.001) -> None:
    """
    自动播放智慧树视频
    
    Args:
        playwright: Playwright 实例
        volume: 音量大小，默认为 0.001
    """
    # 启动浏览器并创建上下文
    browser = playwright.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        headless=False,
    )

    script_path = Path(__file__).parent
    storage_state_path = script_path / "state/zhihuishu_state.json"
    logger.debug(f"Storage state path: {storage_state_path}")

    try:
        # 检查 state.json 是否存在
        if storage_state_path.exists():
            context = browser.new_context(storage_state=storage_state_path)
            logger.debug(f"Loaded storage state from {storage_state_path}")
        else:
            context = browser.new_context()
            storage_state_path.parent.mkdir(parents=True, exist_ok=True)
            logger.debug(f"No storage state file found")

        # 创建页面并执行后续操作
        page = context.new_page()
        url = cast(str, config("ZHIHUISHU_URL"))
        page.goto(url)

        # 点击翻转课程
        page.locator("#flipLessoned img").click()

        # 保存登录状态
        context.storage_state(path=storage_state_path)
        logger.debug(f"Saved storage state to {storage_state_path}")

        # 定位未完成的视频课程
        courses = page.locator(
            "//i[contains(@class, 'zhihuishu-shipin') and not(./ancestor::div[@class='file-item']//div[@class='file-rate']//i[contains(@class, 'zhihuishu-wancheng')])]"
        )

        # 等待元素加载
        courses.last.wait_for()
        total_courses = len(courses.all())
        logger.info(f"找到 {total_courses} 个未完成的视频课程")

        # 遍历未完成的课程
        for idx, course in enumerate(courses.all()[1:], 1):
            logger.info(f"正在处理第 {idx}/{total_courses} 个视频")
            
            # 确保元素可见
            course.scroll_into_view_if_needed()
            time.sleep(random.uniform(3, 10))

            # 点击课程并等待新窗口
            with page.expect_popup() as popup_info:
                course.click()
            logger.debug(f"已点击课程 {idx}/{total_courses}")

            # 处理视频播放页面
            page1 = popup_info.value
            video_element = page1.wait_for_selector("video", state="visible")

            if video_element:
                logger.info("找到视频元素，开始播放")
                # 播放视频
                page1.evaluate(
                    """
                    (video, volume) => {
                        return new Promise(resolve => {
                            video.play(); 
                            video.volume = volume;
                            video.onended = () => resolve();
                        });
                    }
                    """,
                    [video_element,
                    volume]
                )
                logger.info("视频播放完成")
            else:
                logger.warning("未找到视频元素")

            # 关闭视频页面
            time.sleep(random.uniform(1, 3))
            page1.close()

        logger.info("所有视频处理完成！")

    except Exception as e:
        logger.error(f"发生错误: {str(e)}")
        raise
    finally:
        input("按回车键退出...")
        context.close()
        browser.close() 