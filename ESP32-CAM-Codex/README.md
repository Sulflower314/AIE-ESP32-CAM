# AIE 智能视觉门禁 · ESP32-CAM

基于 ESP32-CAM 的智能门禁比赛项目。采用**混合方案**：电脑负责人脸检测与特征提取，板子负责存储特征、判断权限、驱动 OLED 与舵机。目前实现到**第二档**（有人 / 无人自动开关门）。

## 当前进度

已验证跑通：

- OLED 中文显示（有人 / 无人、门开 / 门关）
- WiFi STA 连接手机热点，MJPEG 实时视频流
- 舵机 GPIO15 开关门，5 秒自动关门
- UDP 控制链路：手动发 `P` → 门开、`N` → 门关，`/status` 状态同步
- **真人联调通过（2026-11-24）**：站到摄像头前，`运行检测.bat` 检测到真人脸并发 `P`，OLED 显示「有人」，舵机开门

待完成：

- 复测「人离开后自动关门」与反复进出响应（第二档完整验收项）。
- 第三档：身份门禁（板子 NVS 存特征与权限，电脑端提特征）。
- 第四档：按键菜单 + 断电恢复。

> `firmware/` 里本机保留着上一次成功编译的三件套，可直接双击 `烧录.bat`。**预编译的 app bin 不入库**：它内嵌了本机热点凭据，已被 `.gitignore` 忽略。clone 仓库后需先编译，把 `build/camera_stream.bin` 拷进 `firmware/` 才能烧录。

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
| `camera_stream/` | ESP-IDF 主工程：`main/` 源码、`firmware/` 本机烧录固件（app bin 不入库）、`flash.py` + `烧录.bat`、`sdkconfig.defaults` |
| `pc_detector/` | 电脑端 OpenCV YuNet 人脸检测、`运行检测.bat`、`models/`（232 KB onnx） |
| `oled_only/`、`oled_servo_test/` | 早期 OLED / 舵机单测源码，留作参考 |
| `.workbuddy/`（不入库） | 本机会话记忆与串口调试脚本 |

## 快速开始

### 1. 配置 WiFi（重要）

```bash
cd ESP32-CAM-Codex/camera_stream/main
copy wifi_config.h.example wifi_config.h
```

编辑 `wifi_config.h` 填入自己的热点 SSID / 密码。**该文件已被 `.gitignore` 忽略，绝不提交**；仓库里只有占位符模板。把 `main.c` 的 `WIFI_USE_STA` 改成 `0` 可切回板子自建热点 `ESP32-CAM / 12345678`。

### 2. 编译

环境：ESP-IDF 6.1.1。工程路径必须是纯英文（中文路径 + ccache 会报 `std::filesystem Illegal byte sequence`）。

```powershell
. C:/Espressif/tools/Microsoft.v6.1.1.PowerShell_profile.ps1
$env:IDF_CCACHE_ENABLE = 0
cd ESP32-CAM-Codex/camera_stream
idf.py build
```

修改 `sdkconfig.defaults` 后，需删除 `build/` 和 `sdkconfig` 再全量重编，否则不生效。编译产物 `build/camera_stream.bin` 拷到 `firmware/` 即可用于烧录。

### 3. 烧录

短接 IO0–GND → 双击 `烧录.bat`（`flash.py` 会自动识别 CH340 端口，不要写死 COM3）→ 看到 `Hash of data verified` 后拔 USB、取下短接线、按 RST。

烧录地址：bootloader `0x1000` / 分区表 `0x10000` / app `0x20000`。

### 4. 运行检测

电脑连上同一个热点，从串口监视器读出板子 IP，双击 `pc_detector/运行检测.bat`，输入该 IP。视频窗口出现人脸红框即检测正常；按 `q` 退出。

`detect.py` 直接读 `http://<IP>/stream`，检测到人脸就向板子 UDP 8888 端口发 `P`，无人时发 `N`，并每 0.5 秒重发保持状态（板子 1.5 秒收不到 `P` 就判人已离开并关门）。

## 接口

| 端点 / 通道 | 作用 |
| --- | --- |
| `GET /` | 控制网页（视频 + OPEN/CLOSE 按钮） |
| `GET /stream` | MJPEG 实时流 |
| `POST /open` `/close` | 手动开关门 |
| `GET /status` | 返回 `OPEN` / `CLOSED` |
| `POST /person` `/nobody` | 手动上报有人 / 无人（调试用） |
| UDP `:8888` | `P` 有人、`N` 无人（电脑端实际使用） |

注意：`esp_http_server` 是单任务，MJPEG 流长连接会占死 HTTP 处理，**视频流开着时 `/open` 等 HTTP 请求会超时**，所以控制命令走 UDP。

## 踩过的坑

- `ledc_set_duty_and_update()` 在 IDF 6.x 需先装 fade service，否则 abort 无限重启 → 用 `ledc_set_duty()` + `ledc_update_duty()` + 互斥锁。
- `max_open_sockets` 受 lwIP 限制，`sdkconfig.defaults` 里必须有 `CONFIG_LWIP_MAX_SOCKETS=16`，代码里用 12。
- 任何 `socket()` 调用必须在 `esp_netif_init()` 之后，否则 `tcpip_send_msg_wait_sem (Invalid mbox)` 断言崩溃。
- 网页按钮用 GET 会被手机浏览器缓存 → 改 POST + `Cache-Control: no-store`。
- 抓串口日志是定位崩溃最快的手段，脚本 `.workbuddy/tmp/serial_capture.py` 带容错重试（不入库）。

## 隐私

`wifi_config.h`（明文热点凭据）、`firmware/camera_stream.bin`（预编译固件内嵌凭据）、`.workbuddy/`、`build/`、`sdkconfig`、`managed_components/` 均不入库。提交前可用 `git grep --cached -E "SSID|PASSWORD|<你的密码>"` 自查暂存区。
