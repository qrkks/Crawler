from playwright.sync_api import Playwright
from pathlib import Path
from decouple import config
from loguru import logger
import datetime
import time
from random import uniform
import os
import sys
import threading

# 配置logger
logger.remove()  # 移除默认处理器
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level="DEBUG"
)
logger.add(
    "chaoxing.log",
    rotation="5 MB",
    retention="10 days",
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
    level="DEBUG"
)

script_path = Path(__file__).parent
storage_state_path = script_path / "state/chaoxing_state.json"
logger.debug(f"Script path: {__file__}, Storage path: {storage_state_path}")

# 关机相关常量
SHUTDOWN_TIMEOUT_SECONDS = 300  # 关机倒计时时间（秒）
SHUTDOWN_INPUT_CHECK_INTERVAL = 5  # 检查用户输入的间隔（秒）
SHUTDOWN_COUNTDOWN_INTERVAL = 60  # 显示关机倒计时的间隔（秒）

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
        status: dict = video.evaluate(
            """
            (video) => {
                return {
                    currentTime: video.currentTime,
                    duration: video.duration,
                    paused: video.paused,
                    ended: video.ended,
                    readyState: video.readyState
                };
            }
        """
        )
        
        return True, status
    except Exception as e:
        return False, f"检查视频状态出错: {str(e)}"


def scroll_active_item_to_center(page1):
    """
    将详情页中侧边栏的高亮课程滚动到视口中央
    
    Args:
        page1: 课程详情页面（视频播放页面）
    """
    try:
        # 等待页面完全加载
        page1.wait_for_load_state("networkidle", timeout=10000)
        
        # 尝试多种可能的侧边栏结构
        sidebar_selectors = [
            "#coursetree",           # 常见的课程树ID
            ".catalogue",            # 可能的目录类名
            ".chaptertree",          # 章节树
            ".section-list",         # 章节列表
            "div[class*='sidebar']", # 包含sidebar的类
            "div[class*='menu']",    # 包含menu的类
            ".nav-content"           # 导航内容
        ]
        
        for selector in sidebar_selectors:
            sidebar = page1.locator(selector)
            if sidebar.count() > 0 and sidebar.is_visible():
                logger.debug(f"找到侧边栏: {selector}")
                
                # 尝试查找高亮/当前项
                active_selectors = [
                    "li.active",                 # 激活的列表项
                    "li.current",                # 当前项
                    "li.highlight",              # 高亮项
                    "li[class*='selected']",     # 包含selected的类
                    "li.chapterActive",          # 章节激活类
                    "a.active",                  # 激活的链接
                    "a.orange",                  # 超星可能使用的颜色类
                    "li:has(em.openlock)",       # 包含开锁图标的项
                    "li:has(.currents)",         # 包含currents类的项
                    ".currents",                 # 直接的currents类
                    "[class*='active']"          # 任何包含active的元素
                ]
                
                for active_selector in active_selectors:
                    full_selector = f"{selector} {active_selector}"
                    active_items = page1.locator(full_selector)
                    
                    if active_items.count() > 0:
                        active_item = active_items.first
                        if active_item.is_visible():
                            logger.debug(f"找到高亮项: {full_selector}")
                            
                            # 滚动到元素中央
                            active_item.scroll_into_view_if_needed()
                            
                            # 使用JavaScript确保元素在视口中央
                            page1.evaluate("""
                                (element) => {
                                    element.scrollIntoView({
                                        behavior: 'smooth',
                                        block: 'center'
                                    });
                                    
                                    // 添加一个临时高亮效果
                                    const originalBackground = element.style.backgroundColor;
                                    element.style.backgroundColor = '#ffff99';
                                    setTimeout(() => {
                                        element.style.backgroundColor = originalBackground;
                                    }, 2000);
                                }
                            """, active_item.element_handle())
                            
                            logger.debug("已将高亮项滚动到视口中央")
                            return True
                
                logger.debug(f"在侧边栏 {selector} 中未找到高亮项")
        
        logger.debug("未找到可见的侧边栏或高亮项")
        return False
        
    except Exception as e:
        logger.debug(f"滚动侧边栏高亮项到中央时出错: {str(e)}")
        return False


def try_fullscreen(page, iframe_locator, video_element, video_element_handle):
    """尝试将视频切换到全屏模式"""
    try:
        # 尝试找到全屏按钮并点击
        fullscreen_selectors = [
            ".vjs-fullscreen-control",   # VideoJS全屏按钮
            "button.fullscreen",         # 常见全屏按钮
            "[title='全屏']",            # 带全屏标题的元素
            "[aria-label='全屏']",       # 带全屏标签的元素
            ".fullscreen-btn",           # 全屏按钮类
            ".fullscreen-button"         # 另一种全屏按钮类
        ]
        
        fullscreen_button = None
        for fs_selector in fullscreen_selectors:
            fs_button = iframe_locator.locator(fs_selector)
            if fs_button.count() > 0 and fs_button.is_visible():
                fullscreen_button = fs_button
                break
        
        if fullscreen_button:
            logger.debug("找到全屏按钮，点击进入全屏模式")
            fullscreen_button.click()
        else:
            # 如果找不到全屏按钮，尝试使用JavaScript请求全屏
            logger.debug("未找到全屏按钮，尝试使用JavaScript请求全屏")
            page.evaluate("""
                (video) => {
                    try {
                        if (video.requestFullscreen) {
                            video.requestFullscreen();
                        } else if (video.webkitRequestFullscreen) { /* Safari */
                            video.webkitRequestFullscreen();
                        } else if (video.msRequestFullscreen) { /* IE11 */
                            video.msRequestFullscreen();
                        }
                    } catch(e) {
                        console.log("全屏请求失败:", e);
                    }
                }
            """, video_element_handle)
    except Exception as e:
        logger.debug(f"请求全屏模式时出错: {str(e)}")


def control_video_in_iframe(page, volume, shutdown_after=0, start_time=None, fullscreen=False):
    try:
        # 先等待页面加载完成
        page.wait_for_load_state("networkidle", timeout=15000)  # 增加超时时间

        # 检查页面结构，尝试不同的选择器模式
        iframe_patterns = [
            "#iframe",  # 标准模式
            "iframe",  # 直接iframe
            ".ans-job-finished",  # 超星常用的一个容器类
        ]

        first_iframe = None
        for pattern in iframe_patterns:
            try:
                if page.locator(pattern).count() > 0:
                    logger.debug(f"找到匹配的iframe模式: {pattern}")
                    first_iframe = pattern
                    break
            except Exception:
                continue

        if not first_iframe:
            logger.debug("无法找到匹配的iframe模式")

            # 尝试直接查找视频元素
            if page.locator("video").count() > 0:
                logger.debug("在主页面找到视频元素")
                video_element = page.locator("video").first

                # 播放主页面视频
                video_element_handle = video_element.element_handle()
                page.evaluate(
                    """
                    ([video,volume]) => {
                        video.play();
                        video.volume = volume;
                        video.addEventListener('pause', function() {
                            if (!video.ended) video.play();
                        });
                    }
                    """,
                    [video_element_handle, volume],
                )

                logger.debug("主页面视频开始播放")
                wait_for_video_completion(page, shutdown_after=shutdown_after, start_time=start_time, fullscreen=fullscreen)
                return True

            return False

        # 使用找到的模式获取iframe
        first_iframe_locator = page.frame_locator(first_iframe)

        # 尝试查找视频元素，可能在第一层iframe或嵌套的iframe中
        video_selectors = [
            "#video_html5_api",  # 标准视频选择器
            "video",  # 通用视频标签
            ".vjs-tech",  # 另一种常见的视频类
        ]

        # 首先检查第一层iframe中是否有视频
        first_level_video_found = False
        for selector in video_selectors:
            try:
                if first_iframe_locator.locator(selector).count() > 0:
                    logger.debug(f"在第一层iframe中找到视频: {selector}")
                    video_element = first_iframe_locator.locator(selector).first

                    # 将视频元素滚动到视口中间
                    video_element.scroll_into_view_if_needed()
                    
                    # 额外确保视频在视口中间
                    page.evaluate("""
                        (element) => {
                            // 滚动到元素位置
                            element.scrollIntoView({
                                behavior: 'smooth',
                                block: 'center',     // 垂直居中
                                inline: 'center'     // 水平居中
                            });
                        }
                    """, video_element.element_handle())
                    
                    # 等待滚动完成
                    time.sleep(1)
                    
                    # 继续播放视频
                    video_element_handle = video_element.element_handle()
                    page.evaluate(
                        """
                        ([video,volume]) => {
                            video.play();
                            video.volume = volume;
                            video.addEventListener('pause', function() {
                                if (!video.ended) video.play();
                            });
                        }
                    """,
                        [video_element_handle, volume],
                    )

                    logger.debug("第一层iframe中的视频开始播放")
                    wait_for_video_completion(page, iframe_locator=first_iframe_locator, shutdown_after=shutdown_after, start_time=start_time, fullscreen=fullscreen)
                    first_level_video_found = True
                    break
            except Exception as e:
                logger.debug(f"检查第一层iframe中的视频时出错: {str(e)}")
                continue

        if first_level_video_found:
            return True

        # 检查是否有嵌套的iframe
        nested_iframe_count = 0
        try:
            nested_iframe_count = first_iframe_locator.locator("iframe").count()
            logger.debug(f"找到 {nested_iframe_count} 个嵌套iframe")
        except Exception as e:
            logger.debug(f"检查嵌套iframe时出错: {str(e)}")

        if nested_iframe_count == 0:
            logger.debug("没有找到嵌套的iframe，也没有在第一层iframe中找到视频")
            return False

        # 遍历嵌套的iframe，播放所有找到的视频
        videos_played = 0
        for i in range(nested_iframe_count):
            try:
                nested_iframe_locator = first_iframe_locator.frame_locator(f"iframe >> nth={i}")
                
                # 检查这个嵌套iframe中是否有视频
                for selector in video_selectors:
                    try:
                        if nested_iframe_locator.locator(selector).is_visible(timeout=3000):
                            logger.debug(f"在嵌套iframe {i+1} 中找到视频: {selector}")
                            video_element = nested_iframe_locator.locator(selector)
                            
                            # 将视频元素滚动到视口中间
                            video_element.scroll_into_view_if_needed()
                            
                            # 额外确保视频在视口中间
                            page.evaluate("""
                                (element) => {
                                    element.scrollIntoView({
                                        behavior: 'smooth',
                                        block: 'center',
                                        inline: 'center'
                                    });
                                }
                            """, video_element.element_handle())
                            
                            # 等待滚动完成
                            time.sleep(1)
                            
                            # 播放视频
                            video_element_handle = video_element.element_handle()
                            page.evaluate(
                                """
                                ([video,volume]) => {
                                    video.play();
                                    video.volume = volume;
                                    video.addEventListener('pause', function() {
                                        if (!video.ended) video.play();
                                    });
                                }
                                """,
                                [video_element_handle, volume],
                            )
                            
                            logger.debug(f"嵌套iframe {i+1} 中的视频开始播放")
                            
                            # 如果需要全屏播放
                            if fullscreen:
                                try_fullscreen(page, nested_iframe_locator, video_element, video_element_handle)
                            
                            # 等待视频播放完成
                            wait_for_video_completion(page, iframe_locator=nested_iframe_locator, shutdown_after=shutdown_after, start_time=start_time, fullscreen=fullscreen)
                            videos_played += 1
                            break  # 找到并播放了这个iframe中的视频，继续下一个iframe
                    except Exception as e:
                        logger.debug(f"在嵌套iframe {i+1} 中处理视频选择器 {selector} 时出错: {str(e)}")
                        continue
            except Exception as e:
                logger.debug(f"处理嵌套iframe {i+1} 时出错: {str(e)}")
                continue

        if videos_played > 0:
            logger.debug(f"成功播放了 {videos_played} 个视频")
            return True
        else:
            logger.debug("在所有iframe中都没有找到可播放的视频")
            return False

    except Exception as e:
        logger.debug(f"视频控制初始化失败: {str(e)}")
        return False


def wait_for_video_completion(
    page1,
    timeout=7200,
    shutdown_after=0,
    start_time=None,
    iframe_index=0,
    iframe_locator=None,
    fullscreen=False,
):
    video_start_time = time.time()
    last_time = 0.0
    stuck_count = 0
    shutdown_scheduled = False
    video_completed = False  # 新增标志，用于跟踪视频是否已完成
    last_check_time = time.time()  # 记录上次检查时间，用于防止卡死
    last_countdown_time = 0  # 记录上次显示倒计时的时间
    video_current_time = 0.0  # 存储视频当前时间
    video_duration = 0.0  # 存储视频总时长
    
    # 将start_time转为列表，使其可变，便于在嵌套函数中修改
    if start_time is None:
        start_time_container = [time.time()]
    else:
        start_time_container = [start_time]
    
    def log_status(message: str) -> None:
        nonlocal last_countdown_time  # 声明所有需要的非局部变量
        
        iframe_info = f"iframe {iframe_index+1}" if iframe_index is not None else ""
        # 如果是播放进度消息，增加视频剩余时间信息
        status_message = message
        if "播放进度" in message and video_duration > 0:
            # 计算视频剩余时间（秒）
            video_remaining_seconds = video_duration - video_current_time
            # 转换为分钟:秒格式
            video_remaining_min = int(video_remaining_seconds // 60)
            video_remaining_sec = int(video_remaining_seconds % 60)
            # 添加到原始消息
            status_message = f"{message} | 视频剩余时间: {video_remaining_min}分{video_remaining_sec}秒"
        
        if shutdown_after > 0 and start_time_container[0]:
            elapsed_minutes = (time.time() - start_time_container[0]) / 60
            remaining_minutes = shutdown_after - elapsed_minutes
            
            # 总是在状态消息中添加关机倒计时
            status_message = f"{status_message} | 关机倒计时: {remaining_minutes:.1f}分钟"
            
            logger.info(
                f"视频状态 {iframe_info} | {status_message}"
            )
            
            # 定期在控制台显示倒计时
            current_time = time.time()
            if current_time - last_countdown_time >= SHUTDOWN_COUNTDOWN_INTERVAL:
                if remaining_minutes > 0:
                    print(f"\n[倒计时] 距离关机还有 {remaining_minutes:.1f} 分钟")
                else:
                    print(f"\n[倒计时] 已达到关机时间，即将开始关机流程")
                last_countdown_time = current_time
        else:
            logger.info(f"视频状态 {iframe_info} | {status_message}")
    
    while True:
        try:
            # 检查是否卡死（如果超过30秒没有成功检查视频状态）
            current_time = time.time()
            if current_time - last_check_time > 30:
                logger.warning("视频状态检查可能卡死，尝试恢复...")
                # 尝试刷新页面或其他恢复操作
                try:
                    if fullscreen:
                        # 尝试退出全屏
                        page1.evaluate("""
                            () => {
                                if (document.exitFullscreen) {
                                    document.exitFullscreen();
                                } else if (document.webkitExitFullscreen) {
                                    document.webkitExitFullscreen();
                                } else if (document.msExitFullscreen) {
                                    document.msExitFullscreen();
                                }
                            }
                        """)
                except:
                    pass
                return False  # 返回失败，让外层函数处理

            # 检查是否需要关机
            if shutdown_after > 0 and start_time_container[0]:
                elapsed_minutes = (time.time() - start_time_container[0]) / 60
                if elapsed_minutes >= shutdown_after:
                    logger.info(f"已播放 {elapsed_minutes:.1f} 分钟，准备关机...")
                    # 设置关机倒计时
                    os.system(f"shutdown /s /t {SHUTDOWN_TIMEOUT_SECONDS}")
                    shutdown_scheduled = True
                    
                    try:
                        # 创建一个事件对象，用于控制监听线程
                        shutdown_event = threading.Event()
                        shutdown_cancel = [False]  # 使用列表作为可变对象存储取消状态
                        
                        # 监听线程：监听用户输入并定期检查是否需要取消关机
                        def input_listener():
                            logger.info(f"系统将在{SHUTDOWN_TIMEOUT_SECONDS//60}分钟后关机。随时按 'c' 可取消关机...")
                            start_time_container[0] = time.time()
                            
                            # 显示一次性提示
                            print(f"系统将在{SHUTDOWN_TIMEOUT_SECONDS//60}分钟后关机。")
                            print("- 按 'y' 键确认关机")
                            print("- 按 'c' 键取消关机")
                            print("- 如果什么都不按，系统将继续关机")
                            print(f"你有{SHUTDOWN_TIMEOUT_SECONDS}秒的时间做出选择")
                            
                            import msvcrt  # Windows特定模块，用于非阻塞读取按键
                            
                            # 循环检查用户输入，直到事件被设置或超时
                            while not shutdown_event.is_set() and (time.time() - start_time_container[0]) < SHUTDOWN_TIMEOUT_SECONDS:
                                # 检查是否有按键输入
                                if msvcrt.kbhit():
                                    key = msvcrt.getch().decode('utf-8').lower()
                                    if key == 'c':
                                        logger.info("用户选择取消关机")
                                        os.system("shutdown /a")
                                        shutdown_cancel[0] = True
                                        print("关机已取消！")
                                        shutdown_event.set()
                                        break
                                    elif key == 'y':
                                        logger.info("用户确认关机")
                                        print(f"系统将在{SHUTDOWN_TIMEOUT_SECONDS//60}分钟后关机")
                                        shutdown_event.set()
                                        break
                                
                                # 短暂休眠，减少CPU使用
                                time.sleep(SHUTDOWN_INPUT_CHECK_INTERVAL)
                            
                            # 如果循环正常结束（没有中断），且未取消关机
                            if not shutdown_event.is_set():
                                logger.info("用户未做选择，继续关机流程")
                                print(f"未收到输入，系统将继续关机流程，将在剩余时间后关机")
                        
                        # 启动监听线程
                        listener_thread = threading.Thread(target=input_listener)
                        listener_thread.daemon = True
                        listener_thread.start()
                        
                        # 等待监听线程结束或超时
                        listener_thread.join(SHUTDOWN_TIMEOUT_SECONDS)
                        
                        # 设置事件，确保线程能够正常退出
                        shutdown_event.set()
                        
                        # 如果用户取消了关机，询问用户如何继续
                        if shutdown_cancel[0]:
                            shutdown_scheduled = False
                            print("\n关机已取消！请选择如何继续：")
                            print("1 - 重置计时器（从现在开始重新计算关机时间）")
                            print("2 - 保持原计时（使用原来的关机时间继续计时）")
                            print("3 - 完全取消定时关机（本次运行将不再关机）")
                            
                            timer_choice = input("请输入选项(1/2/3)：").strip()
                            
                            if timer_choice == "1":
                                # 重置计时器
                                start_time_container[0] = time.time()
                                logger.info(f"已重置计时器。新的关机时间将在 {shutdown_after} 分钟后")
                                print(f"计时器已重置，将在 {shutdown_after} 分钟后关机")
                            elif timer_choice == "3":
                                # 完全取消定时关机
                                shutdown_after = 0
                                logger.info("用户选择完全取消定时关机")
                                print("已取消定时关机功能，本次运行不会再自动关机")
                            else:
                                # 默认保持原计时（选项2或无效输入）
                                elapsed_minutes = (time.time() - start_time_container[0]) / 60
                                remaining_minutes = shutdown_after - elapsed_minutes
                                logger.info(f"保持原计时，距离关机还有 {remaining_minutes:.1f} 分钟")
                                print(f"继续使用原计时，距离关机还有 {remaining_minutes:.1f} 分钟")
                            
                            # 询问是否继续播放视频
                            continue_play = input("是否继续播放视频？(y/n)：")
                            if continue_play.lower() != 'y':
                                logger.info("用户选择停止播放")
                                break
                        else:
                            # 用户确认关机或未做选择
                            return
                    
                    except Exception as e:
                        logger.error(f"处理关机选项时出错: {str(e)}")
                        # 出错时取消关机
                        os.system("shutdown /a")
                        logger.info("由于错误，已取消关机")
                        shutdown_scheduled = False
                    return False
            
            # 如果视频已经标记为完成，直接返回成功
            if video_completed:
                return True

            # 获取视频状态
            target_locator = (
                iframe_locator
                if iframe_locator
                else page1.frame_locator("#iframe").frame_locator("iframe").first
            )
            
            # 使用超时机制而不是多线程
            try:
                # 设置较短的超时时间
                page1.set_default_timeout(5000)  # 5秒超时
                success, status = check_video_status(target_locator)
                # 恢复默认超时时间
                page1.set_default_timeout(30000)  # 恢复为30秒
                last_check_time = time.time()  # 更新最后检查时间
            except Exception as e:
                logger.warning(f"视频状态检查出错: {str(e)}")
                # 如果之前已经检测到视频接近完成，则认为是正常结束
                if last_time > 0 and stuck_count == 0:
                    logger.debug("视频可能已经播放完成，但状态检查出错")
                    video_completed = True
                    return True
                return False
            
            if not success:
                log_status(f"检查失败: {status}")
                # 如果之前已经检测到视频接近完成，则认为是正常结束
                if last_time > 0 and stuck_count == 0:
                    logger.debug("视频可能已经播放完成，但无法检测到状态")
                    video_completed = True
                    return True
                return False
            
            ended = bool(status.get("ended", False))  # type: ignore
            current_time = float(status.get("currentTime", 0.0))  # type: ignore
            duration = float(status.get("duration", 0.0))  # type: ignore
            
            # 更新视频时间变量，用于log_status函数
            video_current_time = current_time
            video_duration = duration
            
            if ended:
                log_status("播放完成")
                # 如果是全屏模式，尝试退出全屏
                if fullscreen:
                    try:
                        page1.evaluate("""
                            () => {
                                if (document.exitFullscreen) {
                                    document.exitFullscreen();
                                } else if (document.webkitExitFullscreen) { /* Safari */
                                    document.webkitExitFullscreen();
                                } else if (document.msExitFullscreen) { /* IE11 */
                                    document.msExitFullscreen();
                                }
                            }
                        """)
                        logger.debug("已退出全屏模式")
                    except Exception as e:
                        logger.debug(f"退出全屏模式时出错: {str(e)}")
                video_completed = True
                return True
                
            # 检查视频是否接近完成（超过95%）
            if duration > 0 and current_time > 0:
                progress = (current_time / duration) * 100
                if progress > 95:
                    logger.debug(f"视频接近完成: {progress:.1f}%")
                    # 标记为接近完成状态，如果后续检查失败可能是因为页面已经跳转
                    stuck_count = 0

            if abs(current_time - last_time) < 0.1:
                stuck_count += 1
                if stuck_count >= 3:
                    log_status("视频可能卡住了，尝试恢复播放")
                    control_video_in_iframe(page1, 0, shutdown_after=shutdown_after, start_time=start_time_container[0])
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
                
            # 使用更短的睡眠时间，减少卡死风险
            for _ in range(5):  # 分5次睡眠，每次2秒，总共10秒
                time.sleep(2)
                # 检查是否需要提前退出循环
                if time.time() - video_start_time > timeout:
                    log_status("播放超时")
                    return False
            
        except Exception as e:
            log_status(f"发生错误: {str(e)}")
            # 如果是全屏模式，确保退出全屏
            if fullscreen:
                try:
                    page1.evaluate("""
                        () => {
                            if (document.exitFullscreen) {
                                document.exitFullscreen();
                            } else if (document.webkitExitFullscreen) {
                                document.webkitExitFullscreen();
                            } else if (document.msExitFullscreen) {
                                document.msExitFullscreen();
                            }
                        }
                    """)
                except:
                    pass
            return False


def run(playwright, subject: str, volume: float = 1, shutdown_after: int = 0, fullscreen: bool = False) -> None:
    """
    运行超星自动播放（原始接口，需要提供playwright实例）
    
    Args:
        playwright: Playwright 实例
        subject: 课程名称
        volume: 音量大小，默认为1
        shutdown_after: 播放多少分钟后关机，0表示不关机
        fullscreen: 是否全屏播放视频，默认为False
    """
    # 使用列表包装start_time使其可变
    start_time_container = [time.time()]
    shutdown_scheduled = False
    browser = None
    last_countdown_time = 0  # 记录上次显示倒计时的时间
    
    # 如果设置了关机参数，显示初始倒计时信息
    if shutdown_after > 0:
        print(f"\n======== 关机倒计时 ========")
        print(f"系统设置为播放 {shutdown_after} 分钟后关机")
        print(f"开始计时...\n")
    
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
                # 定期显示倒计时信息
                current_time = time.time()
                elapsed_minutes = (time.time() - start_time_container[0]) / 60
                remaining_minutes = shutdown_after - elapsed_minutes
                
                if current_time - last_countdown_time >= SHUTDOWN_COUNTDOWN_INTERVAL:
                    if remaining_minutes > 0:
                        print(f"\n[倒计时] 距离关机还有 {remaining_minutes:.1f} 分钟")
                    last_countdown_time = current_time
                
                if elapsed_minutes >= shutdown_after:
                    logger.info(f"已播放 {elapsed_minutes:.1f} 分钟，准备关机...")
                    print(f"\n[倒计时] 已达到设定的关机时间 {shutdown_after} 分钟")
                    # 设置关机倒计时
                    os.system(f"shutdown /s /t {SHUTDOWN_TIMEOUT_SECONDS}")
                    shutdown_scheduled = True
                    
                    # 创建一个事件对象，用于控制监听线程
                    shutdown_event = threading.Event()
                    shutdown_cancel = [False]  # 使用列表作为可变对象存储取消状态
                    
                    # 监听线程：监听用户输入并定期检查是否需要取消关机
                    def input_listener():
                        logger.info(f"系统将在{SHUTDOWN_TIMEOUT_SECONDS//60}分钟后关机。随时按 'c' 可取消关机...")
                        listener_start_time = time.time()
                        
                        # 显示一次性提示
                        print(f"系统将在{SHUTDOWN_TIMEOUT_SECONDS//60}分钟后关机。")
                        print("- 按 'y' 键确认关机")
                        print("- 按 'c' 键取消关机")
                        print("- 如果什么都不按，系统将继续关机")
                        print(f"你有{SHUTDOWN_TIMEOUT_SECONDS}秒的时间做出选择")
                        
                        import msvcrt  # Windows特定模块，用于非阻塞读取按键
                        
                        # 循环检查用户输入，直到事件被设置或超时
                        while not shutdown_event.is_set() and (time.time() - listener_start_time) < SHUTDOWN_TIMEOUT_SECONDS:
                            # 检查是否有按键输入
                            if msvcrt.kbhit():
                                key = msvcrt.getch().decode('utf-8').lower()
                                if key == 'c':
                                    logger.info("用户选择取消关机")
                                    os.system("shutdown /a")
                                    shutdown_cancel[0] = True
                                    print("关机已取消！")
                                    shutdown_event.set()
                                    break
                                elif key == 'y':
                                    logger.info("用户确认关机")
                                    print(f"系统将在{SHUTDOWN_TIMEOUT_SECONDS//60}分钟后关机")
                                    shutdown_event.set()
                                    break
                            
                            # 短暂休眠，减少CPU使用
                            time.sleep(SHUTDOWN_INPUT_CHECK_INTERVAL)
                        
                        # 如果循环正常结束（没有中断），且未取消关机
                        if not shutdown_event.is_set():
                            logger.info("用户未做选择，继续关机流程")
                            print(f"未收到输入，系统将继续关机流程，将在剩余时间后关机")
                    
                    # 启动监听线程
                    listener_thread = threading.Thread(target=input_listener)
                    listener_thread.daemon = True
                    listener_thread.start()
                    
                    # 等待监听线程结束或超时
                    listener_thread.join(SHUTDOWN_TIMEOUT_SECONDS)
                    
                    # 设置事件，确保线程能够正常退出
                    shutdown_event.set()
                    
                    # 如果用户取消了关机，询问用户如何继续
                    if shutdown_cancel[0]:
                        shutdown_scheduled = False
                        print("\n关机已取消！请选择如何继续：")
                        print("1 - 重置计时器（从现在开始重新计算关机时间）")
                        print("2 - 保持原计时（使用原来的关机时间继续计时）")
                        print("3 - 完全取消定时关机（本次运行将不再关机）")
                        
                        timer_choice = input("请输入选项(1/2/3)：").strip()
                        
                        if timer_choice == "1":
                            # 重置计时器
                            start_time_container[0] = time.time()
                            logger.info(f"已重置计时器。新的关机时间将在 {shutdown_after} 分钟后")
                            print(f"计时器已重置，将在 {shutdown_after} 分钟后关机")
                        elif timer_choice == "3":
                            # 完全取消定时关机
                            shutdown_after = 0
                            logger.info("用户选择完全取消定时关机")
                            print("已取消定时关机功能，本次运行不会再自动关机")
                        else:
                            # 默认保持原计时（选项2或无效输入）
                            elapsed_minutes = (time.time() - start_time_container[0]) / 60
                            remaining_minutes = shutdown_after - elapsed_minutes
                            logger.info(f"保持原计时，距离关机还有 {remaining_minutes:.1f} 分钟")
                            print(f"继续使用原计时，距离关机还有 {remaining_minutes:.1f} 分钟")
                        
                        # 询问是否继续播放视频
                        continue_play = input("是否继续播放视频？(y/n)：")
                        if continue_play.lower() != 'y':
                            logger.info("用户选择停止播放")
                            break
                    else:
                        # 用户确认关机或未做选择
                        return
            
            count_of_articles += 1
            # 重新获取文章列表
            articles = page1.locator(
                # '//a[not(.//em[@class="openlock"]) and not(.//span[@title="单元作业"])]//span[@class="articlename"]'
                '//a[.//span[@class="articlename"] and not(.//em[@class="openlock"]) and not(.//span[@title="单元作业"])]'
            )

            logger.debug(f"还有{(total_article:=articles.count())}节课")

            if total_article == 0:
                logger.debug("没有更多文章了")
                break  # 如果没有更多文章，退出循环

            # if count_of_articles > number_of_articles:
            #     logger.debug("已经播放了指定数量的课程了")
            #     break

            # 获取第一个文章并点击
            time.sleep(uniform(1, 3))
            article = articles.first
            logger.info(article.inner_text())
            article.wait_for()
            article.click()

            # 等待页面加载
            page1.wait_for_load_state("load")
            
            # 先滚动侧边栏中的高亮项到中央
            scroll_active_item_to_center(page1)

            # 控制视频播放
            if control_video_in_iframe(page1, volume, shutdown_after, start_time_container[0], fullscreen):
                # 等待视频播放完成，传入关机参数
                result = wait_for_video_completion(
                    page1, shutdown_after=shutdown_after, start_time=start_time_container[0], fullscreen=fullscreen
                )
                if result is False:
                    # 检查是否是因为关机而返回
                    elapsed_minutes = (time.time() - start_time_container[0]) / 60
                    if elapsed_minutes >= shutdown_after:
                        # 可能是关机触发的返回
                        return
                    else:
                        logger.debug("视频播放异常，尝试继续处理下一个视频")
                        # 即使视频播放异常，也尝试点击"回到课程"按钮
                        try:
                            # 先尝试刷新页面
                            page1.reload()
                            page1.wait_for_load_state("load", timeout=10000)
                            
                            # 尝试点击"回到课程"按钮
                            if page1.locator("text=回到课程").is_visible(timeout=5000):
                                page1.locator("text=回到课程").click()
                                page1.wait_for_load_state("load")
                                logger.debug("成功返回课程列表")
                                continue  # 继续处理下一个视频
                        except Exception as e:
                            logger.debug(f"尝试恢复失败: {str(e)}")
                            # 如果恢复失败，尝试重新加载课程页面
                            try:
                                page1.goto(page1.url)
                                page1.wait_for_load_state("load", timeout=10000)
                                logger.debug("已重新加载页面")
                                continue  # 继续处理下一个视频
                            except Exception as e2:
                                logger.debug(f"重新加载页面失败: {str(e2)}")
            else:
                logger.debug("视频控制失败，跳过当前视频")

            # 点击回到课程按钮
            try:
                # 增加等待时间，确保页面加载完成
                page1.wait_for_load_state("networkidle", timeout=10000)
                
                # 尝试多种可能的"回到课程"按钮选择器
                back_selectors = [
                    "text=回到课程",
                    "a:has-text('回到课程')",
                    "button:has-text('回到课程')",
                    "[title='回到课程']",
                    ".backBtn",
                    ".back-btn"
                ]
                
                for selector in back_selectors:
                    try:
                        if page1.locator(selector).is_visible(timeout=2000):
                            logger.debug(f"找到返回按钮: {selector}")
                            page1.locator(selector).click()
                            page1.wait_for_load_state("load")
                            break
                    except Exception:
                        continue
                else:
                    # 如果没有找到返回按钮，尝试刷新页面
                    logger.debug("未找到返回按钮，尝试刷新页面")
                    page1.reload()
                page1.wait_for_load_state("load")
            except Exception as e:
                logger.debug(f"返回课程列表失败: {str(e)}")
                # 尝试刷新页面
                try:
                    page1.reload()
                    page1.wait_for_load_state("load", timeout=10000)
                except Exception:
                    # 如果刷新也失败，尝试重新导航到当前URL
                    try:
                        current_url = page1.url
                        page1.goto(current_url)
                        page1.wait_for_load_state("load", timeout=10000)
                    except Exception as e2:
                        logger.debug(f"重新导航失败: {str(e2)}")

        # 使用带超时的输入，防止程序卡在这里
        logger.info("所有视频播放完成，按Enter键退出或等待30秒自动退出")
        try:
            # 创建一个事件用于通知线程退出
            exit_event = threading.Event()
            
            # 创建一个线程来处理输入
            def wait_for_input():
                input("按Enter键退出...")
                exit_event.set()  # 设置事件，通知主线程继续
            
            input_thread = threading.Thread(target=wait_for_input)
            input_thread.daemon = True  # 设置为守护线程
            input_thread.start()
            
            # 等待输入或超时（30秒）
            exit_event.wait(30)
            logger.info("程序退出")
        except Exception as e:
            logger.debug(f"等待用户输入时出错: {str(e)}")

    except KeyboardInterrupt:
        print("\n" + "="*50)
        print("用户中断运行")
        if shutdown_after > 0:
            remaining_minutes = shutdown_after - ((time.time() - start_time_container[0]) / 60)
            print(
                f"已播放 {(time.time() - start_time_container[0]) / 60:.1f} 分钟，原计划 {shutdown_after} 分钟后关机"
            )
            
        if shutdown_scheduled:
            print("检测到关机计划，正在取消关机...")
            cancel_result = os.system("shutdown /a")
            if cancel_result == 0:
                print("关机已取消！系统将不会关闭。")
            else:
                print("取消关机失败，请手动检查系统是否仍将关机。")
        else:
            print("程序已停止。")
        print("=" * 50)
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


def run_chaoxing(subject: str, volume: float = 1, shutdown_after: int = 0, fullscreen: bool = False) -> None:
    """
    运行超星自动播放（简化接口，自动管理playwright实例）
    
    Args:
        subject: 课程名称
        volume: 音量大小，默认为1
        shutdown_after: 播放多少分钟后关机，0表示不关机
        fullscreen: 是否全屏播放视频，默认为False
    """
    from playwright.sync_api import sync_playwright
    
    with sync_playwright() as playwright:
        run(playwright, subject, volume, shutdown_after, fullscreen)


def main():
    """
    主函数，用于命令行调用
    """
    import argparse
    import sys
    from playwright.sync_api import sync_playwright
    
    # 创建命令行参数解析器
    parser = argparse.ArgumentParser(description='超星学习通自动播放视频')
    parser.add_argument('subject', type=str, help='课程名称')
    parser.add_argument('volume', type=float, nargs='?', default=1, help='音量大小，0-1之间，默认为1')
    parser.add_argument('shutdown', type=int, nargs='?', default=0, help='播放多少分钟后关机，0表示不关机')
    parser.add_argument('--fullscreen', '-f', action='store_true', help='全屏播放视频')
    
    # 解析命令行参数
    args = parser.parse_args()
    
    # 使用简化版接口
    run_chaoxing(args.subject, args.volume, args.shutdown, args.fullscreen)


if __name__ == "__main__":
    # 当脚本直接运行时执行main函数
    main()
