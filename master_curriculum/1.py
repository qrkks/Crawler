def my_function():
    global x  # 声明 x 为全局变量
    x = 10  # 在函数内定义并初始化全局变量

my_function()
print(x)  # 输出 10
