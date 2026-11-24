# OLED 和舵机联调

用老师发的 ESP32-CAM 测试四针 OLED 和三线位置舵机。这个工程与原来的 camera_example 是两个文件夹。烧录会把板上当前的拍照程序换成联调程序。

## 断电接线

拔掉 CH340 的 USB，舵机电源也先断开。OLED 的四针排针先焊牢。摄像头板比较宽，OLED 可直接用母对母杜邦线接，或通过面包板上与对应针脚相通的空孔接线。

| OLED 丝印 | ESP32-CAM 丝印 |
| --- | --- |
| GND | GND |
| VDD | 3V3 |
| SCK | IO14 |
| SDA | IO13 |

microSD 卡先取出。CH340 继续按之前已验证的四线连接，串口用 COM3。

舵机下表按常见 SG90 一类、额定电源支持 5V 的三线位置舵机填写。不同型号以外壳标签或说明为准。先拆下舵臂上的机械负载。

| 舵机线常见颜色 | 接法 |
| --- | --- |
| 红线，电源正极 | 单独的 5V 电源正极 |
| 棕线或黑线，地 | 5V 电源负极和 ESP32-CAM 的 GND 相连 |
| 橙线、黄线或白线，信号 | ESP32-CAM 的 IO15 |

舵机电源正极只给舵机供电，共地用面包板的一段蓝色电源轨。ESP32-CAM 仍由 CH340 的 5V 供电。

## 烧录

压缩包里带有编译好的固件。解压到电脑「下载」目录的 oled_servo_test 文件夹。打开 ESP-IDF PowerShell。

用之前成功的手动下载方式。先关闭其他串口监视器。拔掉 CH340 的 USB，接好板上的 IO0–GND 短接线，再插回 USB。保持短接，在 PowerShell 里依次运行：

    Set-Location "$env:USERPROFILE\Downloads\oled_servo_test\firmware"
    python -m esptool --chip esp32 --port COM3 --baud 115200 --before no-reset --after no-reset write-flash "@flash_args"

如果解压到其他地方，把第一行的路径换成实际 firmware 文件夹路径。如果换 USB 口后 COM 号改变，命令里的 COM3 随之修改。看到 Hash of data verified 后，取下 IO0–GND 短接线，然后让舵机上电，按一下板子的 RST。

## 检查结果

- OLED 上方显示 OLED OK，下方从 CLOSED 变成 OPEN，再回到 CLOSED。
- 按 RST 后，舵机先到起始位置，约两秒后转动，再过约两秒回到起始位置。每次复位只执行一轮。
- 可分开测试。只接 OLED 时也能看屏幕状态。OLED 无响应时，程序仍会输出舵机测试信号。
- 如需看日志，运行 python -m serial.tools.miniterm COM3 115200，再按 RST。按 Ctrl+] 退出。No OLED response at 0x3C or 0x3D 时先核对电源和两根信号线。若显示已找到 I²C 地址，屏幕仍黑，请核对屏幕控制器和分辨率。当前使用 SSD1306 128×64 初始化指令。

## 修改源码后重新编译

在含 CMakeLists.txt 的工程根目录运行 idf.py build。新固件和烧录参数出现在 build 目录。再次烧录时，在 build 目录执行上面的 esptool 命令。
