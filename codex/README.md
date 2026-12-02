# AIE ESP32-CAM Door

双击根目录的 [Start Console.bat](Start%20Console.bat) 打开 Windows 门禁控制台。第一次启动需要 Python 3.13，并会联网安装项目依赖。使用串口烧录时，Windows 需要能识别 CH340。

| 运行档位 | 固件模式 |
| --- | --- |
| [二档 · 人脸检测](level2-face-detection/README.md) | 人脸出现开门，离开关门 |
| [三档 · 身份门禁](level3-face-access/README.md) | 识别三类身份，仅授权开门 |
| [四档 · 现场身份管理](level4-face-management/README.md) | 彩色 v1.1.1，三键管理板上人员，操作结束后按中键恢复刷脸 |

当前硬件为经典 ESP32-CAM，目标芯片 `esp32`，摄像头为 GC2145。这套引脚和镜像对应现有板子。赛题中的 ESP32-S3 使用不同的芯片和板级配置，相关资料保存在 [reference](reference/README.md)。

## Wiring

| 外设 | 连接 |
| --- | --- |
| SSD1306 128×64 OLED | SDA → GPIO13，SCL → GPIO14，VDD → 3.3 V，GND → GND |
| 三线舵机 | 信号 → GPIO15，电源按舵机规格单独供电，并与开发板共地 |
| GC2145 | 原板摄像头座，SCCB 使用 I2C1 的 GPIO26、GPIO27 |
| CH340 | TXD → U0R，RXD → U0T，共地。UART 信号使用 3.3 V 电平 |

移除 microSD 卡再测试舵机和 OLED。舵机当前关门脉宽为 1000 μs，开门为 1500 μs。

## 使用控制台

右上角可切换 **中文 / English**。控制台会记住语言偏好，切换时会保留当前页面与已填写的内容。

板上已运行四档彩色 v1.1.0 时，直接启动新版控制台，从第 3 步连接即可。多人同框暂停识别、登记时跳过过暗或模糊的画面，都由电脑处理。要让 OLED 管理结果页支持中键直接恢复刷脸，才需要烧录 v1.1.1。

1. 打开 **固件烧录**，选择固件和版本。四档新版选 **四档 · 彩色版 · v1.1.1**，恢复原版选 **四档 · 彩色归档版 · v1.1.0**。也可以选择归档的 **三档 · 原版 1.0** 。要载入其他经典 ESP32 固件，点 **选择本地固件包**，打开 `flasher_args.json` 或 `flash_args`。原 BAT 配套三档固件也可在此导入，已知旧版写入成功后会自动切换到三档。接入开发板，选 CH340 串口，点 **核对写入配置**。核对版本说明，按界面提示进入烧录模式并写入。完成后按对应档位的说明恢复运行接线，再上电。
2. 烧录默认保留板上的 Wi-Fi 配置。若要指定 2.4 GHz 热点，点 **Wi-Fi → 更改 → 写入热点**。可以勾选 **在这台电脑上记住热点** 并保存。下次可从已保存热点列表读取，也可更新或忘记热点。密码由当前 Windows 用户的凭据管理器保存。
3. 电脑与开发板连接同一网络，展开窗口右上方的 **设备连接**，输入 OLED 上显示的 IP，再点 **测试连接**。运行或重连时也可编辑 IP，点 **切换连接** 后会用新地址重新连接。板载热点为 `AIE-ESP32-CAM`，密码为 `12345678`，此时设备 IP 为 `192.168.4.1`。
4. 在 **实时运行** 选择与板上固件对应的模式，打开 **系统总开关**。右侧可以切换画面、进场记录和日志。三档在控制台的 **人员管理** 登记和修改权限，四档选 **现场管理** 后用板上 OLED 菜单编辑人员，控制台的 **人员管理** 会显示板上保存的名单。打开实时运行前，先关闭浏览器或其他正在使用该视频流的窗口。

## Rebuild from source

在 ESP-IDF 6.1.1 PowerShell 执行。项目所需的摄像头组件位于 `shared/firmware/vendor`，CMake 直接从本目录引用。

```powershell
idf.py -C level2-face-detection/firmware -D PROJECT_VER=1.0.0 build
idf.py -C level3-face-access/firmware -D PROJECT_VER=1.0.0 build
.\.venv\Scripts\python.exe -m tools.flash 3 --from-build level3-face-access/firmware/build --port COM5
```

`shared/firmware/components/aie_gate` 管理门和在场超时。网络、摄像头、OLED 和舵机各在对应模块中。电脑端共用的读流、模型加载和 UDP 常量在 `shared/pc`，三档的匹配和判定发包在三档目录。

两个固件均已用 ESP-IDF 6.1.1 编译并校验。沿用现有分区布局应用区剩余约 2% 空间。摄像头、OLED 和舵机的新版联动需在实际板子上验收。

## Local files

- 三档当前使用 `level3-face-access/data/faces.json`。旧归档库保存在同目录下的 `archive-faces.json`。两份库均为本地数据，并已加入 Git 忽略规则。
- `reference/legacy-level3` 保存了旧第三档的完整固件镜像作为回退资料。新版构建和运行从自己的目录读取文件。
- ESP-IDF 用于重新编译固件。控制台自带已编译镜像，通过项目 Python 环境烧录。OLED 的中文姓名显示使用系统中文字体，缺少字体时使用内置状态文字。
