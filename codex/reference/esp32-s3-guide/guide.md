# ESP32-S3 智能视觉门禁系统 参赛技术支持与开发环境配置指南

------------------------------------------------------------------------

## 目录

1.  [开始之前：资料与安装包](#1-开始之前资料与安装包)
2.  [开发环境安装](#2-开发环境安装)
3.  [认识开发板：ESP32-S3 N16R8](#3-认识开发板esp32-s3-n16r8)
4.  [工程烧录与串口监视](#4-工程烧录与串口监视)
5.  [新建工程时必须检查的配置](#5-新建工程时必须检查的配置)
6.  [常见问题排查](#6-常见问题排查)
7.  [比赛开发建议与验收提醒](#7-比赛开发建议与验收提醒)

------------------------------------------------------------------------

# 1. 开始之前：资料与安装包

## 1.1 百度网盘安装包

提供一份 Windows x64
环境安装包，建议优先使用统一提供的版本，减少不同电脑、不同工具链版本造成的环境差异。

**百度网盘分享：**

    【超级会员V6】通过百度网盘分享的文件：软件安装包
    链接:https://pan.baidu.com/s/1LO02Z-jt97wTmvdisAXR0g?pwd=o69r 
    复制这段内容打开「百度网盘APP 即可获取」

### 安装包内文件如下：

| 文件名                            | 用途                                       | 是否必需                 |
|-----------------------------------|--------------------------------------------|--------------------------|
| `VSCodeUserSetup-x64-1.111.0.exe` | VS Code 编辑器                             | 必需                     |
| `Git-2.53.0.2-64-bit.exe`         | Git 版本控制工具                           | 必需                     |
| `archive_v5.5.3_windows-x64.zst`  | ESP-IDF v5.5.3 离线工具链压缩包            | 必需                     |
| `eim-gui-windows-x64.exe`         | ESP-IDF Installation Manager（安装管理器） | 必需                     |
| `flash_download_tool.zip`         | Espressif 独立烧录工具                     | 可选，常规开发通常不需要 |



## 1.2 说明

本项目建议统一使用 **ESP-IDF v5.5.3**。如果自行安装其他版本，可能遇到组件版本、API或编译工具链不匹配的问题。比赛不以安装工具链、解决网络代理问题作为考察重点。

------------------------------------------------------------------------

# 2. 开发环境安装

以下步骤对应了安装指引截图，可以直接配合截图操作。

## 2.1 安装 VS Code

下载地址：<https://code.visualstudio.com/Download>

以 Windows 11、64 位电脑为例：

1.  选择 Windows 版本。
2.  选择 **System Installer -- x64** 下载。
3.  下载完成后运行安装程序，按照提示完成安装。

![VS Code 安装指引](assets/01-vscode-install.png)

## 2.2 安装 Git

下载地址：<https://git-scm.com/install/windows>

以 Windows 11、64 位电脑为例：

1.  在 Windows 下载区域找到 **Other Git for Windows downloads**。
2.  选择 **Standalone Installer -- Git for Windows/x64 Setup**。
3.  下载并运行安装程序，按照默认安装向导完成安装。

![Git 安装指引](assets/02-git-install.png)

Git 主要用于获取和管理开源工程，后续可用于获取 Espressif 官方 ESP-WHO、ESP-IDF 等示例工程，建议完成安装。

## 2.3 下载 ESP-IDF 离线安装包

下载地址：<https://dl.espressif.cn/dl/eim/?tab=offline>

1.  打开页面后选择 **Offline Installer**。
2.  选择 Windows 操作系统。
3.  选择 ESP-IDF **v5.5.3**。
4.  下载页面提供的两个文件：
    - ESP-IDF
      离线整合包：`archive_v5.5.3_windows-x64.zst`（这个文件较大，下载通常耗时较久，建议尽早安装）
    - ESP-IDF 安装器：`eim-gui-windows-x64.exe`

## 2.4 安装 ESP-IDF

1.  双击运行 `eim-gui-windows-x64.exe`。
2.  选择 **离线安装（Offline Installation）**。
3.  在存档路径处选择下载好的 ESP-IDF `.zst` 离线整合包。
4.  点击开始安装，等待安装完成。
5.  安装完成后，根据安装器提示执行驱动安装（这一步要用管理员权限）

![ESP-IDF 安装步骤](assets/04-esp-idf-install.png)

安装目录需要选择一个不含中文、空格和特殊字符的路径。后续 VS Code
扩展配置需要指向这套 ESP-IDF 环境。

## 2.5 在 VS Code 中安装 ESP-IDF 扩展

1.  打开 VS Code。
2.  点击左侧扩展图标，或按 `Ctrl + Shift + X`。
3.  搜索 `ESP-IDF`。
4.  安装 Espressif Systems 发布的 **ESP-IDF** 扩展。

![ESP-IDF 扩展安装](assets/05-esp-idf-extension.png)

## 2.6 安装 C/C++ 扩展

在 VS Code 扩展商店中搜索并安装 **C/C++ Extension Pack**。

![C/C++ 扩展安装](assets/06-cpp-extension.png)

该扩展主要提供 C/C++ 代码补全、跳转和 IntelliSense 等编辑体验。它不是
ESP-IDF 编译器本身。

------------------------------------------------------------------------

# 3. 认识开发板：ESP32-S3 N16R8

## 3.1 N16R8 分别代表什么？

本项目使用的开发板规格为 **ESP32-S3 N16R8**：

| 标识  | 含义        | 主要用途                                         |
|-------|-------------|--------------------------------------------------|
| `N16` | 16 MB Flash | 保存程序固件、模型数据、文件及持久化数据         |
| `R8`  | 8 MB PSRAM  | 运行时外部内存，用于图像缓存、模型推理等大块数据 |

### Flash 和 PSRAM 不是一回事（感兴趣可阅读）

- **Flash（闪存）**：更像设备的长期存储空间。程序烧录后保存在 Flash
  中，断电后数据仍可保留。
- **PSRAM（外部
  RAM）**：更像运行时工作区。摄像头图像、帧缓冲区和模型运行时数据可能占用大量内存，PSRAM
  可以缓解 ESP32-S3 片内 SRAM 容量有限的问题。

``` mermaid
flowchart TB
    A["ESP32-S3 主芯片"] --> B["16 MB Flash（N16）"]
    A --> C["8 MB PSRAM（R8）"]
    B --> D["程序固件 / 模型文件 / 持久化数据"]
    C --> E["摄像头帧缓冲区"]
    C --> F["AI 模型运行时数据 / 图像处理缓存"]
    A --> G["片内 SRAM"]
    G --> H["实时任务 / 栈 / DMA 等内部资源"]
```

**为什么要在软件里配置？**

硬件上焊接了 16 MB Flash 和 8 MB
PSRAM，不代表软件会自动按正确方式使用它们。工程配置需要告诉 ESP-IDF：

- Flash 的实际容量是多少；
- 外部 PSRAM 是否存在；
- PSRAM 使用何种接口模式；
- PSRAM 如何加入内存分配体系。

因此，**硬件有什么**与**软件是否正确识别并使用这些硬件**是两件事。

## 3.2 摄像头配置

本次比赛统一使用同一款 ESP32-S3-CAM 开发板及配套摄像头。摄像头驱动和图像采集部分建议参考 Espressif 官方 ESP-WHO 示例工程 `human_face_detect`。

参考时，应结合本次使用的开发板确认摄像头型号、GPIO 引脚映射及初始化配置，不要直接照搬其他开发板的引脚定义，也不要随意修改已经匹配的摄像头参数。

## 3.3 排针参考
可以结合开发板淘宝链接里的详情信息参考。
**这张表只用于辨认排针，不代表这些 GPIO 全部都能自由使用。** 摄像头、Flash/PSRAM、USB 和串口可能已经占用其中部分引脚。

| 排针一侧 | 丝印   | 对应功能                        |
|----------|--------|---------------------------------|
| 左侧     | `RST`  | 复位                            |
| 左侧     | `TX`   | GPIO43 / UART0 TX               |
| 左侧     | `RX`   | GPIO44 / UART0 RX               |
| 左侧     | `IO19` | GPIO19                          |
| 左侧     | `IO20` | GPIO20                          |
| 左侧     | `IO0`  | GPIO0 / 启动下载相关            |
| 左侧     | `GND`  | 地                              |
| 左侧     | `3V3`  | 3.3 V 电源引脚                  |
| 右侧     | `IO41` | GPIO41                          |
| 右侧     | `IO40` | GPIO40                          |
| 右侧     | `IO39` | GPIO39                          |
| 右侧     | `IO38` | GPIO38                          |
| 右侧     | `IO47` | GPIO47                          |
| 右侧     | `IO14` | GPIO14                          |
| 右侧     | `GND`  | 地                              |
| 右侧     | `VCC`  | 板卡电源输入/供电端，建议5V输入 |

## 3.4 引脚使用注意

开发板排针上的 GPIO 不一定都是空闲引脚。使用
OLED、按键和舵机前，先检查当前工程的板级引脚定义。

特别注意：

- GPIO43、GPIO44 常用于 UART0 串口收发；
- GPIO0 与启动/下载模式有关，不建议随意作为普通按键引脚；
- GPIO19、GPIO20 可能与 USB 功能有关；
- 摄像头所使用的 GPIO 不能再随意分配给 OLED、按键或舵机；
- Flash/PSRAM 使用的引脚不能当作普通 GPIO 使用；
- 以当前开发板版本和实际工程的引脚定义为准。

------------------------------------------------------------------------

# 4. 工程烧录与串口监视

## 4.1 硬件连接：USB-TTL 转串口

本次比赛使用的 ESP32-S3 开发板没有板载 USB 转串口接口，需要通过 USB-TTL 模块连接电脑，实现程序烧录和串口通信。

连接方式如下：

| USB-TTL 模块 | ESP32-S3 开发板 | 说明                   |
|--------------|-----------------|------------------------|
| TXD          | RX（GPIO44）    | 串口接收               |
| RXD          | TX（GPIO43）    | 串口发送               |
| GND          | GND             | 共地                   |
| 5V 电源      | VCC             | 为开发板供电，比如电脑 |

注意事项：

1.  TXD 和 RXD 需要交叉连接，即一方的 TX 接另一方的 RX。
2.  ESP32-S3 的 UART 通信使用 3.3V 逻辑电平，USB-TTL 的 TXD/RXD
    信号必须为 3.3V，不能使用 5V 逻辑电平。
3.  开发板的 VCC 使用 5V 供电，最简单的方式是从 USB-TTL 的 5V 取电

## 4.2 进入下载模式与程序烧录

ESP32-S3 通过 BOOT（GPIO0）和 RST 引脚控制启动模式。当需要通过 USB-TTL
手动烧录程序时，按照以下步骤操作：

1.  将开发板的 IO0 与 GND 用跳线短接，使芯片进入下载模式。
2.  按一下板载 RST（复位）按键。
3.  在 esp-idf 扩展页面最下方工具栏点击烧录（“闪电⚡图标”），烧录方式选 UART

烧录完成后，断开 IO0 与 GND 的短接，按下 RST 按钮，开发板即可重新启动并运行刚刚烧录的程序。

## 4.3 串口监视

烧录完成后，可以通过 ESP-IDF 的串口监视功能查看程序运行日志，在 esp-idf 扩展页面最下方工具栏点击“监视器”（电脑图标）即可

注意：串口通常不能同时被多个程序占用。如果需要使用 Python
脚本接收摄像头拍摄的图片，应先关闭 ESP-IDF 串口监视器，再运行对应脚本。

------------------------------------------------------------------------

# 5. 新建工程与参考示例

## 5.1 必须检查的基础配置

ESP-IDF 的配置属于具体工程。新建工程后，请确认以下项目：

1. **目标芯片：** 设置为 ESP32-S3。

   ```powershell
   idf.py set-target esp32s3
   ```

2. **Flash 容量：** 在 `idf.py menuconfig` 中进入 `Serial flasher config` → `Flash size`，设置为 **16 MB**。

3. **PSRAM：** 在 `menuconfig` 的 `Component config` → `ESP PSRAM` 中启用外部 PSRAM，模式选择 **Octal**，容量设置为 **8 MB** 或自动检测。

配置完成后保存，并重新执行：

```powershell
idf.py reconfigure
idf.py build
```

## 5.2 建议参考的官方示例工程

不必从空白工程开始编写所有功能。建议先找到对应的官方示例，确认其能够正常编译运行，再将需要的功能整合到自己的项目中。

| 示例工程 | 参考用途 |
|---|---|
| ESP-WHO `human_face_detect` | 摄像头图像采集、人脸检测 |
| ESP-WHO `human_face_recognition` | 人脸特征提取、登记与身份匹配 |
| ESP-IDF `generic_gpio` | GPIO 输入、按键读取 |
| ESP-IDF `i2c_basic` | I²C 通信，可作为 OLED 驱动开发的起点 |
| ESP-IDF `ledc_basic` | LEDC PWM 输出，可用于舵机控制 |
| ESP-IDF `nvs_rw_value` | NVS 数据读写，可用于保存登记信息和实现断电恢复 |

可以在 Espressif 的官方 GitHub 仓库中查找这些示例：

- [ESP-WHO](https://github.com/espressif/esp-who)
- [ESP-IDF](https://github.com/espressif/esp-idf)

**注意：** 示例工程是功能实现的参考起点，不一定能不经修改直接运行在当前开发板上。使用时应留意 ESP-IDF 版本、组件依赖、摄像头引脚配置及外设连接。

# 6. 常见问题排查

## 6.1 新工程提示找不到 `xtensa-esp32s3-elf-gcc`

**现象：**

VS Code 提示：

``` text
xtensa-esp32s3-elf-gcc was not found.
Please install xtensa-esp32s3-elf-gcc and ensure it's in your PATH.
```

**可能原因：**

- 当前 VS Code 窗口没有正确加载 ESP-IDF 环境；
- 新工作区没有使用已安装的 ESP-IDF v5.5.3；
- ESP-IDF 扩展指向了错误的工具链或 Python 环境。

**建议处理：**

1.  在 VS Code 中打开 ESP-IDF 扩展配置向导；
2.  选择已经安装的 ESP-IDF v5.5.3 环境；
3.  检查工具链与 Python 环境路径；
4.  使用 ESP-IDF 扩展提供的终端重新打开工程；
5.  必要时执行扩展提供的 Doctor 检查命令。

如果旧窗口能够正常编译、新窗口不能，优先检查两个窗口的工作区配置和环境加载情况，不要立即重装整套工具链。

## 6.2 编辑器提示头文件找不到，但实际 build 成功

VS Code 的 C/C++ IntelliSense 与 ESP-IDF
实际编译过程不是同一套检查机制。

如果编辑器中出现红色波浪线，但：

``` powershell
idf.py build
```

能够正常完成，可能只是 IntelliSense 没有正确读取工程的编译参数。

先确认真实编译结果，再处理编辑器索引配置。不要仅凭红色波浪线判断工程一定无法编译。

## 6.3 `esp_flash.h: No such file or directory`

这类问题通常需要检查组件依赖声明。

例如，若 `main` 组件使用了 SPI Flash 相关头文件，需要在
`main/CMakeLists.txt` 的组件依赖中声明对应组件。ESP-IDF
中相关组件名通常为 `spi_flash`。

示例：

``` cmake
idf_component_register(
    SRCS "hello_world_main.c"
    INCLUDE_DIRS "."
    REQUIRES spi_flash
)
```

实际工程可能还需要其他组件，请根据代码中使用的头文件逐项检查。

## 6.4 组件依赖下载卡住，例如停在 `espressif/esp-dl`

ESP-IDF
组件管理器可能需要从组件服务器下载依赖。网络可达不代表所有依赖下载、解压和解析都一定成功。

建议按顺序检查：

1.  确认当前终端位于工程根目录；
2.  确认工程根目录下存在 `CMakeLists.txt`；
3.  查看 `idf_component.yml` 中声明的依赖；
4.  查看 `managed_components/` 是否已经生成对应组件；
5.  如果使用本地组件，确认组件目录层级正确。

例如，本地组件目录应类似：

``` text
project/
├─ components/
│  └─ esp-dl/
│     ├─ CMakeLists.txt
│     ├─ include/
│     └─ ...
```

不要意外多套一层目录，导致实际结构变成：

``` text
components/
└─ esp-dl/
   └─ esp-dl/
      └─ CMakeLists.txt
```

同时避免同一个组件在本地 `components/`
和其他管理位置存在多个互相冲突的版本。

处理完依赖问题后，可以重新执行：

``` powershell
idf.py reconfigure
idf.py build
```

如果比赛现场网络环境不稳定，建议提前下载并验证所需的示例工程与组件依赖，避免将依赖下载速度作为选手能力评价依据。

## 6.5 CMake 报错：`CONFIGURE_DEPENDS is invalid for script and find package modes`

**典型现象：**

在组件的 `CMakeLists.txt` 中使用：

``` cmake
file(GLOB embed_files CONFIGURE_DEPENDS "${PROJECT_DIR}/faces/*.jpg")
```

随后在 ESP-IDF 组件依赖解析阶段报错。

**处理方向：**

在相关组件脚本中，先移除 `CONFIGURE_DEPENDS`：

``` cmake
file(GLOB embed_files "${PROJECT_DIR}/faces/*.jpg")
```

如果新增或删除了嵌入图片，重新执行：

``` powershell
idf.py reconfigure
idf.py build
```

## 6.6 图片明明叫 `.jpg`，JPEG 解码仍然失败

**原因：**

仅修改文件后缀并不会改变文件真实编码格式。

例如，把 PNG 文件重命名为 `photo.jpg`，文件内容仍然是 PNG，JPEG
解码器无法正确解析。

**正确做法：**

使用图片编辑器或图像处理工具，将 PNG 文件真正导出为 JPEG
格式，而不是只修改扩展名。

JPEG 文件通常以 `FF D8 FF` 开始；PNG 文件通常以 `89 50 4E 47` 开始。

如果日志出现：

``` text
JPEG segment format error
Failed to parse jpeg header
```

优先检查图片的真实编码格式、文件是否损坏，以及嵌入工程的文件是否为转换后的版本。

## 6.7 Python 接收图片时一直等待 `JPEG_BEGIN`

检查：

- 开发板固件是否真的输出 `JPEG_BEGIN`；
- Python 脚本使用的 COM 口是否正确；
- 波特率是否匹配；
- VS Code 串口监视器是否仍占用该 COM 口；
- 固件是否已经进入拍照流程。

一个串口通常不能同时被多个程序独占打开。运行 Python
接收脚本前，请先关闭其他串口监视程序。

## 6.8 摄像头能取帧，但人脸检测偶尔为 0

人脸检测受以下因素影响：

- 人脸在画面中的大小；
- 人脸角度；
- 环境光照；
- 镜头距离；
- 遮挡；
- 图像清晰度。

建议先在固定距离、正脸、光线稳定的条件下建立基准，再逐步改变角度、距离和光照。

**偶发检测失败不等于模型完全不可用；但如果系统需要据此控制门禁，就必须进一步处理连续帧状态、超时和误放行风险。**

## 6.9 人脸检测成功，但身份识别结果不稳定

检测与识别是两个阶段。检测到人脸后，识别仍然可能受到图像质量、登记样本、光照和姿态影响。

建议：

1.  登记照片尽量清晰、正脸；
2.  测试时尽量保持合理距离；
3.  使用多张不同但质量合格的登记样本；
4.  观察相似度分布，而不是只看单帧结果；
5.  不要直接把某一次测试得到的相似度阈值当作通用标准；
6.  门禁逻辑应对未知身份和不确定结果默认拒绝放行。

## 6.10 编译成功但烧录失败

依次检查：

1.  是否选择了正确的 COM 口；
2.  USB 线是否支持数据传输；
3.  USB-UART 驱动是否正常；
4.  串口是否被其他程序占用；
5.  是否需要手动进入下载模式；
6.  USB-TTL 的 TX/RX 是否交叉连接；
7.  UART 电平是否为 3.3 V；
8.  开发板供电是否稳定。

------------------------------------------------------------------------

# 7. 比赛开发建议与验收提醒

## 7.1 推荐开发顺序

建议按"先单模块、再系统集成"的顺序开发：

``` mermaid
flowchart TD
    A["环境安装与工程编译"] --> B["确认 Flash / PSRAM"]
    B --> C["摄像头初始化与取帧"]
    C --> D["人脸检测"]
    D --> E["人脸登记与身份识别"]
    E --> F["OLED / 舵机联动"]
    F --> G["按键菜单与身份管理"]
    G --> H["非易失性存储与断电恢复"]
```

每完成一个模块，先单独验证，再加入主循环。这样更容易定位问题。

## 7.2 推荐的工程目录组织

可以参考以下组织方式，实际项目可按需要调整：

``` text
your_project/
├─ CMakeLists.txt
├─ sdkconfig
├─ sdkconfig.defaults
├─ partitions.csv
├─ main/
│  ├─ CMakeLists.txt
│  ├─ main.c
│  ├─ camera/
│  ├─ display/
│  ├─ servo/
│  ├─ buttons/
│  └─ recognition/
├─ components/
├─ managed_components/
└─ build/
```

优先保证工程结构清楚、组件依赖明确、每个模块能够独立调试。
