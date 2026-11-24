# AIE 智能视觉门禁 · ESP32-CAM

基于 ESP32-CAM 的智能门禁比赛项目。采用**混合方案**：电脑负责人脸检测、特征提取与身份比对（特征库存本地 `faces.json`），板子只接收判定结果、驱动 OLED 与舵机。第二档已完整封版，第三档身份门禁代码已完成、待烧录实测。

## 当前进度

已验证跑通：

- OLED 中文显示（有人 / 无人、门开 / 门关）
- WiFi STA 连接手机热点，MJPEG 实时视频流；热点凭据烧录时交互询问、不落盘
- 舵机 GPIO15 开关门，5 秒自动关门
- UDP 控制链路：手动发 `P` → 门开、`N` → 门关，`/status` 状态同步
- **第二档真人联调通过**：站到摄像头前，`运行检测.bat` 检测到真人脸并发 `P`，OLED 显示「有人」，舵机开门；人离开关门、反复进出均实测通过

待完成：

- 第三档烧录实测：登记至少两人，验证授权 / 已登记禁止 / 未登记三类结果。
- 第四档：按键菜单 + 断电恢复（按钮引脚未接，见下方说明）。

> `firmware/` 里本机保留着编译好的三件套，可直接双击 `烧录.bat`（热点凭据由脚本在烧录时注入 NVS）。**预编译 app bin 不入库**，clone 仓库后需先编译，把 `build/camera_stream.bin` 拷进 `firmware/` 才能烧录。

## 硬件与接线

| 部件 | 参数 / 连接 |
| --- | --- |
| 主控 | ESP32-CAM，ESP32-D0WD-V3，4 MB Flash，目标芯片 `esp32` |
| 摄像头 | **GC2145**（无硬件 JPEG，必须 RGB565 + 软件转 JPEG，画质偏紫、噪点多属传感器限制） |
| OLED | SSD1306 128×64，I2C0：SDA=GPIO13，SCL=GPIO14，地址 0x3C/0x3D |
| 摄像头 SCCB | I2C1：SDA=GPIO26，SCL=GPIO27（与 OLED 不同总线，不冲突） |
| 舵机 | GPIO15，50 Hz；摄像头 XCLK 占用 LEDC_TIMER_0/CHANNEL_0，舵机必须用 TIMER_1/CHANNEL_1 |
| 串口 | CH340，TXD→U0R，RXD→U0T，5V 供电，信号 3.3V |

**热点必须开 2.4 GHz**：ESP32-CAM 不支持 5 GHz。iPhone 个人热点要打开「最大兼容性」，否则板子连不上。

## 目录

| 路径 | 内容 |
| --- | --- |
| `camera_stream/` | ESP-IDF 主工程：`main/` 源码、`firmware/` 本机烧录固件（app bin 不入库）、`flash.py` + `烧录.bat`、`sdkconfig.defaults`（热点凭据不存文件，烧录时询问） |
| `pc_detector/` | 电脑端 OpenCV YuNet 人脸检测、`运行检测.bat`、`models/`（232 KB onnx） |
| `oled_only/`、`oled_servo_test/` | 早期 OLED / 舵机单测源码，留作参考 |
| `.workbuddy/`（不入库） | 本机会话记忆与串口调试脚本 |

## 快速开始

### 1. 配置 WiFi（烧录时问你，零文件、零编译）

**不用提前配置任何文件。** 双击 `烧录.bat` 后，脚本会先问你：

```
WiFi SSID: 
WiFi password: 
```

输入 2.4 GHz 热点的名称和密码（都直接显示，方便看清有没有输错）。**SSID 大小写敏感**，大小写写错会连不上（比如名字里的 `Pro` 写成 `pro` 就失败）。脚本据此临时生成 NVS 镜像写入板子 `nvs` 分区（`0x11000`，24 KB），**烧完立刻删除临时文件**。密码不落盘、不进仓库，固件里也没有。换热点只需重跑 `烧录.bat` 再输一次，不用重新编译。

若 NVS 里没有凭据（例如只烧了 app），板子会自动回退到自建热点 `ESP32-CAM / 12345678`，串口打印警告。

> 注意：注入会覆盖整个 NVS 分区。人脸特征**不存板子**（存在电脑的 `faces.json`），所以重烧不会丢失身份数据。

### 2. 编译

环境：ESP-IDF 6.1.1。工程路径必须是纯英文（中文路径 + ccache 会报 `std::filesystem Illegal byte sequence`）。

```powershell
. C:/Espressif/tools/Microsoft.v6.1.1.PowerShell_profile.ps1
$env:IDF_CCACHE_ENABLE = 0
cd ESP32-CAM-Codex/camera_stream
idf.py build
```

修改 `sdkconfig.defaults` 后，需删除 `build/` 和 `sdkconfig` 再全量重编，否则不生效。编译产物 `build/camera_stream.bin` 拷到 `firmware/` 即可用于烧录。

改热点配置**不需要**走这一步——只有改固件源码才需要重编译。

### 3. 烧录

短接 IO0–GND → 双击 `烧录.bat`（`flash.py` 自动识别 CH340 端口，不要写死 COM3）→ 看到 `Hash of data verified` 后拔 USB、取下短接线、按 RST。

烧录地址：bootloader `0x1000` / 分区表 `0x10000` / app `0x20000` / **NVS 配置 `0x11000`**。

脚本在烧录前会先问你热点名和密码，再调用 ESP-IDF 的 `nvs_partition_gen.py` 生成临时镜像，烧完自动删除；`烧录.bat` 用的是 IDF 自带 Python（`C:\Espressif\tools\python\v6.1.1`），若换了 SDK 路径请设置 `IDF_PATH`。

### 4. 运行检测

电脑连上同一个热点，从串口监视器读出板子 IP，双击 `pc_detector/运行检测.bat`，输入该 IP。视频窗口出现人脸红框即检测正常；按 `q` 退出。

`detect.py` 直接读 `http://<IP>/stream`，检测到人脸就向板子 UDP 8888 端口发 `P`，无人时发 `N`，并每 0.5 秒重发保持状态（板子 1.5 秒收不到 `P` 就判人已离开并关门）。这是第二档的演示脚本。

### 5. 第三档：身份门禁

第三档用**登记 + 识别**两步。**电脑负责检测、提特征和身份比对**（特征库存在本地 `faces.json`，git-ignored），**板子只接收判定结果并控门**——板上不存任何人脸数据。需要 `pc_detector/models/` 下的两个模型：YuNet（检测，232 KB）+ SFace（识别，37 MB）。

**第一步：登记用户**（每个用户做一次）

双击 `pc_detector/登记人脸.bat`，输入板子 IP、用户 ID（0–7）、权限（1 允许 / 0 禁止）、名字，然后正脸对着摄像头，脚本自动采 8 帧取平均特征，归一化后存进本地 `pc_detector/faces.json`。

建议登记至少两人：一个授权（权限 1），一个禁止（权限 0），用于演示三类判定。登记时正脸、光线充足、多帧稳定，识别才准。注意人脸要**完整入镜**（离摄像头约 30–50 cm），半张脸检测不到。

**第二步：运行识别**

双击 `pc_detector/运行门禁.bat`，输入板子 IP。有人站到摄像头前时，电脑提特征、本地余弦比对，只把结果码发给板子：

| 结果 | 视频窗口 | OLED | 门 |
| --- | --- | --- | --- |
| 授权人员 | `AUTHORIZED x.xx` | `AUTHORIZED` + 门开 | 开，人走后自动关 |
| 已登记但禁止 | `NO ACCESS x.xx` | `NO ACCESS` + 门关 | 不开 |
| 未登记人员 | `UNREGISTERED x.xx` | `UNKNOWN` + 门关 | 不开 |

窗口里的 `x.xx` 是余弦相似度，命令行会打印每次比对的名字和数值，方便调试。阈值在 `face_store.py` 的 `MATCH_THRESHOLD`（默认 0.25），改它不用重编译。人离开后板子自动关门，下次重新判权。

**管理特征库**：直接编辑/删除 `pc_detector/faces.json`（本地文件），或用 Python 调 `face_store.clear() / remove(id)`。第四档的按键菜单尚未实现。

## 接口

| 端点 / 通道 | 作用 |
| --- | --- |
| `GET /` | 控制网页（视频 + OPEN/CLOSE 按钮） |
| `GET /stream` | MJPEG 实时流 |
| `POST /open` `/close` | 手动开关门 |
| `GET /status` | 返回 `OPEN` / `CLOSED` |
| `POST /person` `/nobody` | 手动上报有人 / 无人（调试用） |
| UDP `:8888` | 第三档：`A` 授权开门、`D` 禁止、`U` 未登记、`K` 保活、`N` 关门（电脑判定后发结果码）；第二档遗留：`P` 有人开、`N` 无人关 |

注意：`esp_http_server` 是单任务，MJPEG 流长连接会占死 HTTP 处理，**视频流开着时 `/open` 等 HTTP 请求会超时**，所以控制命令走 UDP。

## 踩过的坑

- `ledc_set_duty_and_update()` 在 IDF 6.x 需先装 fade service，否则 abort 无限重启 → 用 `ledc_set_duty()` + `ledc_update_duty()` + 互斥锁。
- `max_open_sockets` 受 lwIP 限制，`sdkconfig.defaults` 里必须有 `CONFIG_LWIP_MAX_SOCKETS=16`，代码里用 12。
- 任何 `socket()` 调用必须在 `esp_netif_init()` 之后，否则 `tcpip_send_msg_wait_sem (Invalid mbox)` 断言崩溃。
- 网页按钮用 GET 会被手机浏览器缓存 → 改 POST + `Cache-Control: no-store`。
- 本工程分区表偏移是 `0x10000`（非默认 `0x8000`），NVS 分区在 `0x11000`；别照抄网上的 `0x9000`。
- 抓串口日志是定位崩溃最快的手段，脚本 `.workbuddy/tmp/serial_capture.py` 带容错重试（不入库）。

## 隐私

热点凭据**从不写进任何文件**：每次烧录时由脚本交互式询问，临时 NVS 镜像烧完即删。`.workbuddy/`、`build/`、`sdkconfig`、`managed_components/` 也均不入库。**仓库和固件里都不含任何真实凭据**，提交前可用 `git grep --cached -E "PASSWORD|<你的密码>"` 自查暂存区。
