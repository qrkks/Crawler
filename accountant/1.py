from loguru import logger
from icecream import ic
import datetime


# 配置 icecream 使用自定义输出函数
ic.configureOutput(
    prefix=lambda: f"{datetime.datetime.now()}|",
    includeContext=True,
)
# ic.configureOutput(includeContext=True)

logger.trace("Trace message")
logger.debug("Debug message")
logger.info("Info message")
logger.warning("Warning message")

logger.error("Error message")
logger.critical("Critical message")

ic("Hello")
ic({"a": 1, "b": 2})
ic((a := 1), (b := 2))
ic(a)
logger.debug(b)

ic((c := []).append(1))
ic(c)


# 字典字面量（多个键值对时）
my_dict: dict[str, str] = {"key1": "value1", "key2": "value2", "key3": "value3"}

# 列表字面量（多个元素时）
my_list: list[int | float] = [1, 2, 3, 4, 234, 5, 4, 3, 3, 3, 5, 5.2, 2.3]
my_list.append(7)


def foo(a: int, b: int) -> int:
    return a + b


foo(1, 2)
