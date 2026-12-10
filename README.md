# AIE 智能视觉门禁

「有 AI 有 E」精英挑战赛赛题 B 项目。ESP32-CAM 把彩色视频传给 Windows 电脑，电脑用 YuNet 检测人脸、用 SFace 比对身份。开发板根据识别结果更新 OLED 并控制舵机。Windows 控制台提供实时画面、人员名单和固件烧录入口。

**四档彩色固件 v1.1.2** 随仓库提供。单人刷脸时，只要授权人脸持续在镜头前，门就保持打开。离场后，电脑连续约半秒检测不到人脸才发出关门指令。升级旧版需要同时使用本仓库的电脑端程序和 v1.1.2 固件。

## 选择档位

| 档位 | 操作方式 |
| --- | --- |
| [二档 · 人脸检测](codex/level2-face-detection/README.md) | 检测到人脸就开门，离场后关门。 |
| [三档 · 身份门禁](codex/level3-face-access/README.md) | 在 Windows 控制台登记人员和设置权限，仅对授权人员开门。 |
| [四档 · 现场身份管理](codex/level4-face-management/README.md) | 用板上的 OLED 和三个按键登记、改权限或删除用户。板上最多保存 8 人，断电后保留名单。 |

## 在 Windows 启动

1. 下载仓库源码并解压，安装 Python 3.13，双击 [`codex/Start Console.bat`](codex/Start%20Console.bat)。首次启动需要联网安装依赖。
2. 首次烧录或从旧版升级时，用 CH340 连接开发板，在 **固件烧录** 中选 **四档 · 彩色版 · v1.1.2**，按向导接线、写入并恢复运行接线。板子运行该版本时可直接连接。
3. 让电脑和开发板接入同一网络。在 **设备连接** 输入 OLED 显示的 IP，点 **测试连接**。使用板载热点时，连接 `AIE-ESP32-CAM`（密码 `12345678`），板子 IP 为 `192.168.4.1`。
4. 在 **实时运行** 选 **现场管理**，打开系统总开关。板上按中键进入菜单，选 `ENROLL`，再把新用户设为 `ACCESS ALLOWED`。登记完成后按中键返回刷脸首页。

验收时，让授权人员单独入镜并停留超过 5 秒，确认门保持打开。人员走出画面后确认门关闭，再入镜应能重新开门。

## 硬件与源码

随附固件对应经典 ESP32-CAM（目标芯片 `esp32`）、GC2145 摄像头、SSD1306 OLED、舵机和三个按键。舵机需要单独供电，并与开发板共地。使用比赛资料里的 ESP32-S3 时，请按对应板型配置。[四档接线图](codex/reference/level4-single-side-wiring.png) · [接线与编译说明](codex/README.md) · [官方赛题](codex/reference/contest-brief.pdf)

- `codex/level2-face-detection`、`codex/level3-face-access`、`codex/level4-face-management` 保存各档电脑端程序和板端固件。
- `codex/shared` 保存通用摄像头、OLED、舵机驱动和识别代码，`codex/tools` 保存 Windows 控制台和烧录工具。
- [四档 v1.1.0 归档发布包](https://github.com/Sulflower314/AIE-ESP32-CAM/releases/tag/level4-1.1.0) 用于回退。[历史工程与诊断资料](codex/reference/README.md) 可查阅旧版接线和测试源码。
