from playwright.sync_api import Playwright, sync_playwright
from pathlib import Path
from decouple import config
from loguru import logger
from icecream import ic
import datetime
from typing import Any
import time
from random import uniform

ic.configureOutput(
    prefix=lambda: f"{datetime.datetime.now()}|",
    includeContext=True,
)

script_path = Path(__file__).parent
storage_state_path = script_path / "state/chaoxing_state.json"
ic(script_path, storage_state_path)

first_iframe_locator: Any = None
second_iframe_locator: Any = None


def control_video_in_iframe(page):
    global first_iframe_locator, second_iframe_locator
    # 等待 iframe 加载完成
    first_iframe_locator = page.frame_locator("#iframe")  # 替换为你的 iframe 的选择器

    second_iframe_locator = first_iframe_locator.frame_locator("#ext-gen1050 > iframe")

    # 等待 video 元素加载完成（在 iframe 中）
    second_iframe_locator.locator("#video_html5_api").wait_for()  # 等待 video 元素加载

    # 获取 video 元素
    video_element = second_iframe_locator.locator(
        "#video_html5_api"
    )  # 替换为正确的选择器

    try:
        ic(second_iframe_locator.frame_content)
    except Exception:
        ic("没有farme_content", Exception)

    # 将 Locator 转换为 ElementHandle
    video_element_handle = video_element.element_handle()
    ic(video_element_handle)

    # 控制视频播放
    page.evaluate(
        """
        (video) => {
            video.play();  // 播放视频
        }
    """,
        video_element_handle,
    )

    ic("Video playback started!")


def run(playwright: Playwright, subject: str) -> None:
    browser = playwright.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        headless=False,
    )
    if storage_state_path.exists():
        # 如果 state.json 文件存在，加载存储状态
        context = browser.new_context(storage_state=storage_state_path)
        logger.warning(f"Loaded storage state from {storage_state_path}")

        page = context.new_page()
        page.goto(config("CHAOXING_URL"))  # type: ignore
    else:
        # 如果 state.json 文件不存在，创建新的上下文并保存状态
        context = browser.new_context()
        context.storage_state(path="chaoxing_state.json")
        logger.error(
            f"No storage state file found, creating new context and saving state."
        )

        page = context.new_page()
        page.goto(
            "https://passport2.chaoxing.com/login?fid=12&refer=http%3A%2F%2Fi.chaoxing.com%2Fbase%3Ft%3D1732675476657&space=2"
        )
        page.get_by_placeholder("手机号/超星号").click()
        page.get_by_placeholder("手机号/超星号").fill(config("mobile"))  # type: ignore
        page.get_by_placeholder("手机号/超星号").press("Tab")
        page.get_by_placeholder("学习通密码").fill(config("password"))  # type: ignore
        page.get_by_role("button", name="登录").click()

    with page.expect_popup() as page1_info:
        page.locator('iframe[name="frame_content"]').content_frame.get_by_role(
            "link", name=subject
        ).click()

    context.storage_state(path=storage_state_path)

    page1 = page1_info.value
    articles = page1.locator(
        '//a[.//span[@class="articlename"] and not(.//em[@class="openlock"]) and not(.//span[@title="单元作业"])]'
    )
    # '//a[not(.//em[@class="openlock"])]//span[@class="articlename"]'

    articles.last.wait_for()
    ic(total_article := articles.count())

    for idx, article in enumerate(articles.all()):
        ic(f"{(idx+1)}/{total_article}")
        logger.info(article.inner_text())
        time.sleep(uniform(1, 3))
        article.click()
        control_video_in_iframe(page1)
        # # task_1 = first_iframe_locator.locator("i").inner_text()
        # # task_2 = (
        # #     page1.locator("#iframe")
        # #     .content_frame.get_by_label("任务点未完成")
        # #     .nth(1)
        # #     .inner_text()
        # # )
        # # ic(task_1, task_2)
        input(f"Press Enter to {idx+2}/{total_article} if this article has finished...")
        page1.get_by_text("回到课程").click()
    # ---------------------
    input("Press Enter to end...")
    context.close()
    browser.close()
