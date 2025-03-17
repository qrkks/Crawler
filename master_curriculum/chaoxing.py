from playwright.sync_api import Playwright
from pathlib import Path
from decouple import config
from loguru import logger
from icecream import ic
import datetime
import time
from random import uniform
import os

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
        status: dict = video.evaluate("""
            (video) => {
                return {
                    currentTime: video.currentTime,
                    duration: video.duration,
                    paused: video.paused,
                    ended: video.ended,
                    readyState: video.readyState
                };
            }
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
        page.evaluate(
            """
            ([video,volume]) => {
                video.play();
                video.volume = volume;
                // 确保视频不会自动暂停
                video.addEventListener('pause', function() {
                    if (!video.ended) video.play();
                });
            }
        """,
            [video_element_handle, volume],
        )

        ic("视频开始播放")
        return True

    except Exception as e:
        ic(f"视频控制初始化失败: {str(e)}")
        return False


def wait_for_video_completion(page1, timeout=7200, shutdown_after=0, start_time=None):
    video_start_time = time.time()
    last_time = 0.0
    stuck_count = 0
    shutdown_scheduled = False
    
    def log_status(message: str) -> None:
        if shutdown_after > 0 and start_time:
            elapsed_minutes = (time.time() - start_time) / 60
            remaining_minutes = shutdown_after - elapsed_minutes
            logger.info(f"视频状态 | {message} | 距离关机还有 {remaining_minutes:.1f} 分钟")
        else:
            logger.info(f"视频状态 | {message}")
    
    while True:
        try:
            # 检查是否需要关机
            if shutdown_after > 0 and start_time:
                elapsed_minutes = (time.time() - start_time) / 60
                if elapsed_minutes >= shutdown_after:
                    logger.info(f"已播放 {elapsed_minutes:.1f} 分钟，准备关机...")
                    os.system("shutdown /s /t 60")  # Windows系统，60秒后关机
                    shutdown_scheduled = True
                    input("系统将在60秒后关机，按回车立即关机，Ctrl+C取消关机...")
                    os.system("shutdown /s /t 0")  # 立即关机
                    return False
            
            # 获取视频状态
            success, status = check_video_status(page1.frame_locator("#iframe").frame_locator("iframe").first)
            
            if not success:
                log_status(f"检查失败: {status}")
                return False
            
            ended = bool(status.get('ended', False)) # type: ignore
            current_time = float(status.get('currentTime', 0.0)) # type: ignore
            duration = float(status.get('duration', 0.0)) # type: ignore
            
            if ended:
                log_status("播放完成")
                return True
                
            if abs(current_time - last_time) < 0.1:
                stuck_count += 1
                if stuck_count >= 3:
                    log_status("视频可能卡住了，尝试恢复播放")
                    control_video_in_iframe(page1, 0)
                    stuck_count = 0
            else:
                stuck_count = 0
                
            last_time = current_time
            
            if time.time() - video_start_time > timeout:
                log_status("播放超时")
                return False
                
            if duration > 0:
                progress = (current_time / duration) * 100
                log_status(f"播放进度: {progress:.1f}%")
                
            time.sleep(10)
            
        except Exception as e:
            log_status(f"发生错误: {str(e)}")
            return False


def run(playwright: Playwright, subject: str, volume: float = 1, shutdown_after: int = 0) -> None:
    """
    运行超星自动播放
    
    Args:
        playwright: Playwright 实例
        subject: 课程名称
        volume: 音量大小，默认为1
        shutdown_after: 播放多少分钟后关机，0表示不关机
    """
    start_time = time.time()
    shutdown_scheduled = False
    browser = None
    
    try:
        browser = playwright.chromium.launch(
            executable_path=r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            headless=False,
        )
        
        if storage_state_path.exists():
            context = browser.new_context(storage_state=storage_state_path)
            logger.warning(f"Loaded storage state from {storage_state_path}")
            page = context.new_page()
            # 尝试访问页面，如果失败可能是登录状态过期
            try:
                page.goto(str(config("CHAOXING_URL")), timeout=10000)
                # 检查是否需要重新登录（可以通过检查页面标题或特定元素）
                if "登录" in page.title():
                    raise Exception("登录状态已过期")
            except Exception as e:
                logger.warning(f"使用已保存状态失败，尝试重新登录: {str(e)}")
                # 删除过期的状态文件
                storage_state_path.unlink(missing_ok=True)
                # 重新创建 context
                context.close()
                context = browser.new_context()
                page = context.new_page()
                # 执行登录流程
                do_login(page)
        else:
            context = browser.new_context()
            page = context.new_page()
            do_login(page)

        # 保存新的登录状态
        context.storage_state(path=storage_state_path)

        with page.expect_popup() as page1_info:
            page.locator('iframe[name="frame_content"]').content_frame.get_by_role(
                "link", name=subject
            ).click()

        page1 = page1_info.value
        page1.wait_for_load_state("load")  # 等待课程页面加载

        count_of_articles = 0
        while True:
            # 检查是否需要关机（主循环中的检查）
            if shutdown_after > 0:
                elapsed_minutes = (time.time() - start_time) / 60
                if elapsed_minutes >= shutdown_after:
                    logger.info(f"已播放 {elapsed_minutes:.1f} 分钟，准备关机...")
                    os.system("shutdown /s /t 60")
                    shutdown_scheduled = True
                    input("系统将在60秒后关机，按回车立即关机，Ctrl+C取消关机...")
                    os.system("shutdown /s /t 0")
                    return
            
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
                # 等待视频播放完成，传入关机参数
                result = wait_for_video_completion(page1, shutdown_after=shutdown_after, start_time=start_time)
                if result is False:
                    # 检查是否是因为关机而返回
                    elapsed_minutes = (time.time() - start_time) / 60
                    if elapsed_minutes >= shutdown_after:
                        # 可能是关机触发的返回
                        return
                    else:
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

    except KeyboardInterrupt:
        print("\n" + "="*50)
        print("用户中断运行")
        if shutdown_after > 0:
            remaining_minutes = shutdown_after - ((time.time() - start_time) / 60)
            print(f"已播放 {(time.time() - start_time) / 60:.1f} 分钟，原计划 {shutdown_after} 分钟后关机")
            
        if shutdown_scheduled:
            print("检测到关机计划，正在取消关机...")
            cancel_result = os.system("shutdown /a")
            if cancel_result == 0:
                print("关机已取消！系统将不会关闭。")
            else:
                print("取消关机失败，请手动检查系统是否仍将关机。")
        else:
            print("程序已停止。")
        print("="*50)
        logger.info("用户中断运行")
        
    except Exception as e:
        logger.error(f"运行出错: {str(e)}")
        if shutdown_scheduled:
            print("\n由于错误，正在取消关机...")
            os.system("shutdown /a")
            print("关机已取消！")
        raise
        
    finally:
        if shutdown_scheduled:
            try:
                logger.info("最终检查：确保取消关机...")
                os.system("shutdown /a")
            except:
                pass
                
        # 安全关闭浏览器
        if browser:
            try:
                browser.close()
            except Exception as e:
                # 忽略浏览器关闭错误
                logger.debug(f"关闭浏览器时出错（可以忽略）: {str(e)}")


def do_login(page):
    """处理登录流程"""
    try:
        # 确保环境变量存在
        if not config("mobile") or not config("password"):
            raise ValueError("请在.env文件中配置 mobile 和 password")

        page.goto(
            "https://passport2.chaoxing.com/login?fid=12&refer=http%3A%2Fi.chaoxing.com%2Fbase%3Ft%3D1732675476657&space=2"
        )
        page.get_by_placeholder("手机号/超星号").click()
        page.get_by_placeholder("手机号/超星号").fill(config("mobile"))
        page.get_by_placeholder("手机号/超星号").press("Tab")
        page.get_by_placeholder("学习通密码").fill(config("password"))
        page.get_by_role("button", name="登录").click()

        # 等待登录成功
        page.wait_for_load_state("networkidle")

        # 验证登录是否成功
        if "登录" in page.title():
            raise Exception("登录失败，请检查用户名和密码")

        logger.info("登录成功")

    except Exception as e:
        logger.error(f"登录失败: {str(e)}")
        raise
