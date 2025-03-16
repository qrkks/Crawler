from playwright.sync_api import Playwright, sync_playwright
from pathlib import Path
from decouple import config
from loguru import logger
from icecream import ic
import datetime
import time
from random import uniform

ic.configureOutput(
    prefix=lambda: f"{datetime.datetime.now()}|",
    includeContext=True,
)

script_path = Path(__file__).parent
storage_state_path = script_path / "state/chaoxing_state.json"
ic(__file__, script_path, storage_state_path)

# first_iframe_locator: Any = None
# second_iframe_locator: Any = None


def control_video_in_iframe(page, volume):
    # global first_iframe_locator, second_iframe_locator
    # 等待 iframe 加载完成
    first_iframe_locator = page.frame_locator("#iframe")  # 替换为你的 iframe 的选择器

    second_iframe_locator = first_iframe_locator.frame_locator("#ext-gen1050 > iframe")

    # 等待 video 元素加载完成（在 iframe 中）
    second_iframe_locator.locator("#video_html5_api").wait_for()  # 等待 video 元素加载

    # 获取 video 元素
    video_element = second_iframe_locator.locator(
        "#video_html5_api"
    )  # 替换为正确的选择器

    # try:
    #     ic(second_iframe_locator.frame_content)
    # except Exception:
    #     ic("没有farme_content", Exception)

    # 将 Locator 转换为 ElementHandle
    video_element_handle = video_element.element_handle()
    ic(video_element_handle)

    # 控制视频播放
    try:
        page.evaluate(
            """
            ([video,volume]) => {
                video.play();  // 播放视频
                video.volume = volume;  // 设置音量
            }
        """,
            [video_element_handle, volume],
        )
        ic("Video playback started!")
    except Exception as e:
        ic("Error starting video playback:", str(e))
        return


def run(playwright: Playwright, subject: str, volume: float = 1) -> None:
    browser = playwright.chromium.launch(
        executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        headless=False,
    )

    if storage_state_path.exists():
        context = browser.new_context(storage_state=storage_state_path)
        logger.warning(f"Loaded storage state from {storage_state_path}")
        page = context.new_page()
        page.goto(config("CHAOXING_URL"))  # type: ignore
    else:
        context = browser.new_context()
        context.storage_state(path="chaoxing_state.json")
        logger.error(
            f"No storage state file found, creating new context and saving state."
        )
        page = context.new_page()
        page.goto(
            "https://passport2.chaoxing.com/login?fid=12&refer=http%3A%2Fi.chaoxing.com%2Fbase%3Ft%3D1732675476657&space=2"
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
    page1.wait_for_load_state("load")  # 等待课程页面加载

    count_of_articles = 0
    while True:
        count_of_articles += 1
        # 重新获取文章列表
        articles = page1.locator(
            # '//a[not(.//em[@class="openlock"]) and not(.//span[@title="单元作业"])]//span[@class="articlename"]'
            '//a[.//span[@class="articlename"] and not(.//em[@class="openlock"]) and not(.//span[@title="单元作业"])]'
        )

        ic(f"还有{(total_article:=articles.count())}节课")

        if total_article == 0:
            ic("没有更多文章了")
            break  # 如果没有更多文章，退出循环

        # if count_of_articles > number_of_articles:
        #     ic("已经播放了指定数量的课程了")
        #     break

        # 获取第一个文章并点击
        time.sleep(uniform(1, 3))
        article = articles.first
        logger.info(article.inner_text())
        article.wait_for()
        article.click()

        # 控制视频播放
        control_video_in_iframe(page1, volume)

        # # 等待视频播放完成（可以改为自定义的等待方式，比如等待视频结束）
        while page1.locator("#video_html5_api").evaluate("video => !video.ended") == True:
            time.sleep(5)  # 检查视频是否播放完毕
        # input(
        #     f"Press Enter to 1/{total_article} article if this article has finished..."
        # )

        # 点击回到课程按钮
        page1.locator("text=回到课程").wait_for(state="visible")  # 等待元素可见
        page1.locator("text=回到课程").click()  # 点击元素

        page1.wait_for_load_state("load")  # 等待页面加载完成

    input("Press Enter to end...")
    context.close()
    browser.close()
