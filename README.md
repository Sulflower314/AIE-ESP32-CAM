# AIE 智能视觉门禁

这是「有 AI 有 E」精英挑战赛赛题 B 的门禁项目。经典 ESP32-CAM 采集彩色视频，Windows 电脑完成人脸识别。板端接收识别结果，更新 OLED 状态并控制舵机。控制台提供实时预览、人员管理和固件烧录。

**四档彩色最终版 v1.1.0** 的 Windows 发布包包含控制台、二至四档预编译固件、人脸模型、接线图和源码。[下载 ZIP](https://github.com/Sulflower314/AIE-ESP32-CAM/releases/download/level4-1.1.0/AIE-ESP32-CAM-Level4-v1.1.0.zip) · [发布说明](https://github.com/Sulflower314/AIE-ESP32-CAM/releases/tag/level4-1.1.0)

## 档位功能

| 档位 | 功能 | 操作说明 |
| --- | --- | --- |
| 二档 · 人脸检测 | 检测到人脸时开门，离场或通信超时后关门 | [二档](codex/level2-face-detection/README.md) |
| 三档 · 身份门禁 | 电脑依据本机名单区分授权、禁行和未登记人员，仅对授权人员开门 | [三档](codex/level3-face-access/README.md) |
| 四档 · 现场管理 | 沿用三档的电脑比对流程。用板上的 OLED 和按键登记、改权限或删除用户 | [四档](codex/level4-face-management/README.md) |

四档将人脸特征和通行权限写入板载 NVS，最多保存 8 人，断电后可恢复。电脑在首次连接、检测到板子重启或名单变更后读取名单，并用 YuNet 检测人脸、用 SFace 提取特征并比对身份。

## 快速开始

1. 在 Windows 解压发布包后双击 `Start Console.bat`。首次启动需要 Python 3.13 和网络，脚本会安装运行依赖。
2. 使用 CH340 串口连接开发板，在 **固件烧录** 选择 **四档 · 彩色最终版 · v1.1.0**，按界面提示核对接线、写入并重新上电。板上已运行该版本时，可直接连接。
3. 让电脑和开发板接入同一 2.4 GHz Wi-Fi，在 **设备连接** 输入 OLED 显示的 IP 并测试连接。使用板载热点时，电脑连接 `AIE-ESP32-CAM`，密码是 `12345678`，设备地址是 `192.168.4.1`。
4. 在 **实时运行** 选择 **现场管理** 并开启系统总开关。用板上的按键进入 OLED 菜单管理人员，在控制台的 **人员管理** 查看同步后的名单。

## 硬件与源码

预编译固件对应经典 ESP32-CAM（目标芯片 `esp32`）、GC2145 摄像头、SSD1306 OLED、舵机和三颗按键。舵机单独供电并与开发板共地。[四档接线图](codex/reference/level4-single-side-wiring.png)

当前控制台、固件源码与编译说明位于 `codex/`。早期的摄像头、OLED 和舵机工程保存在三档标签中，四档按键诊断工程保存在定版提交中。[当前项目说明](codex/README.md) · [早期工程](https://github.com/Sulflower314/AIE-ESP32-CAM/tree/level3-1.0/ESP32-CAM-Codex) · [菜单诊断源码与镜像](https://github.com/Sulflower314/AIE-ESP32-CAM/tree/88b025c5fb003f469293e444889757a61f156a61/codex/level4-menu-test) · [官方赛题](codex/reference/contest-brief.pdf)
