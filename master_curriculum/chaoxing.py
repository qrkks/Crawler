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


def check_video_status(iframe_locator):
    """检查视频状态的辅助函数"""
    try:
        # 检查视频是否存在
        video = iframe_locator.locator("#video_html5_api")
        if not video.is_visible():
            return False, "视频元素不可见"
        
        # 检查视频状态
        status = video.evaluate("""
            video => ({
                currentTime: video.currentTime,
                duration: video.duration,
                paused: video.paused,
                ended: video.ended,
                readyState: video.readyState
            })
        """)
        
        return True, status
    except Exception as e:
        return False, f"检查视频状态出错: {str(e)}"

def control_video_in_iframe(page, volume):
    try:
        first_iframe_locator = page.frame_locator("#iframe")
        # 使用更灵活的选择器
        second_iframe_locator = first_iframe_locator.frame_locator("iframe").first
        
        # 等待视频元素加载，设置超时时间
        video_element = second_iframe_locator.locator("#video_html5_api")
        video_element.wait_for(timeout=10000)  # 10秒超时
        
        video_element_handle = video_element.element_handle()
        
        # 初始化视频
        page.evaluate("""
            ([video,volume]) => {
                video.play();
                video.volume = volume;
                // 确保视频不会自动暂停
                video.addEventListener('pause', function() {
                    if (!video.ended) video.play();
                });
            }
        """, [video_element_handle, volume])
        
        ic("视频开始播放")
        return True
        
    except Exception as e:
        ic(f"视频控制初始化失败: {str(e)}")
        return False

def wait_for_video_completion(page1, timeout=7200):  # 默认最长等待2小时
    """等待视频播放完成的改进函数"""
    start_time = time.time()
    last_time = 0
    stuck_count = 0
    
    while True:
        try:
            # 获取视频状态
            success, status = check_video_status(page1.frame_locator("#iframe").frame_locator("iframe").first)
            
            if not success:
                ic(f"视频状态检查失败: {status}")
                return False
                
            if status['ended']:
                ic("视频播放完成")
                return True
                
            # 检查视频是否卡住
            if abs(status['currentTime'] - last_time) < 0.1:
                stuck_count += 1
                if stuck_count >= 3:  # 连续3次检测到视频未播放
                    ic("视频可能卡住了，尝试恢复播放")
                    control_video_in_iframe(page1, 0)  # 重新开始播放
                    stuck_count = 0
            else:
                stuck_count = 0
                
            last_time = status['currentTime']
            
            # 检查是否超时
            if time.time() - start_time > timeout:
                ic("视频播放超时")
                return False
                
            # 打印播放进度
            if status['duration'] > 0:
                progress = (status['currentTime'] / status['duration']) * 100
                ic(f"播放进度: {progress:.1f}%")
                
            time.sleep(5)  # 每5秒检查一次状态
            
        except Exception as e:
            ic(f"等待视频完成时发生错误: {str(e)}")
            return False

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
        if control_video_in_iframe(page1, volume):
            # 等待视频播放完成
            if not wait_for_video_completion(page1):
                ic("视频播放异常，跳过当前视频")
        else:
            ic("视频控制失败，跳过当前视频")

        # 点击回到课程按钮
        try:
            page1.locator("text=回到课程").wait_for(state="visible", timeout=5000)
            page1.locator("text=回到课程").click()
            page1.wait_for_load_state("load")
        except Exception as e:
            ic(f"返回课程列表失败: {str(e)}")
            # 尝试刷新页面
            page1.reload()

    input("Press Enter to end...")
    context.close()
    browser.close()
