# 四档 · 现场身份管理

当前硬件是经典 ESP32-CAM 和 GC2145。PC 沿用三档的 YuNet 人脸检测、SFace 特征提取和余弦相似度比对，首次看到人脸时比对一次，持续在场时每 3 秒复核。识别时，PC 把匹配的编号发回板子，由板端按当前权限控制舵机。

板上可保存 8 名用户，编号为 U01 至 U08。人脸特征和权限保存在独立 NVS 分区。PC 首次连接或发现板子重启时读取一次用户库，登记、权限修改和删除也各在写入成功后同步一次。PC 将用户库缓存于内存，断线后可补同步。两端在受信任的本地网络联调。

四档最终版为 **彩色 v1.1.0**，使用 GC2145 的 RGB565 采集和 MJPEG 视频。控制台右上角显示收到的实际视频帧率。

## 烧录和运行

1. 双击 [Start Console.bat](../Start%20Console.bat)，在 **固件烧录** 中选 **四档 · 彩色最终版 · v1.1.0**，在 **核对写入配置** 核对版本说明和串口。按界面提示断电后从 U0R 拔下右键，接上 CH340 的 TXD，短接 IO0 和 GND 后上电，再开始烧录。
2. 烧完断电，拔下 IO0 短接线和接到 U0R 的 TXD，接回右键。再上电，屏幕应显示 `LEVEL 4 FACE ACCESS` 和 IP。新版固件和电脑脚本配套使用。
3. 让电脑和板子连同一网络。使用板载热点时，电脑连 `AIE-ESP32-CAM`，密码为 `12345678`，板子 IP 为 `192.168.4.1`。在控制台的 **设备连接** 填入 OLED 上的 IP，点 **测试连接**。四档连接测试会检查视频和板端控制是否都能连接。
4. 在 **实时运行** 选 **现场管理**，开启系统总开关。板上登记时，画面会显示取景框和采集进度。**人员管理** 可查看同步后的编号和通行权限。开始前先关闭浏览器视频页和其他正在读流的窗口。

也可以单独使用 [Flash Level 4.bat](../Flash%20Level%204.bat) 烧录，或使用 [Run Level 4.bat](../Run%20Level%204.bat) 打开独立预览。

灰度 v1.2.0 在本次实机测试中出现过网页可打开但不出图的情况，作为实验包归档。[灰度实验包](../reference/experimental-level4/README.md)

## 菜单和实机验收

左键 K1（IO2）切换，中键 K2（IO12）进入或确认，右键 K3（U0R）返回或取消。

1. **登记 A。** 首页按中键，选 `ENROLL`。默认 `ACCESS DENIED`，按左键切换到 `ACCESS ALLOWED`，再按中键开始采集。人脸对准电脑预览里的框，单人保持稳定，采满 8 帧。OLED 出现 `USER SAVED` 后按两次右键回到首页。
2. **验证开门和关门。** A 单独入镜，OLED 应显示编号和 `AUTHORIZED`，舵机开门约 2 秒后自动复位。A 离开、再入镜，应能再次开门。未登记者入镜应显示 `UNKNOWN FACE`，舵机保持关闭。
3. **现场改权限。** 从首页进菜单，选 `USER LIST`。左键浏览编号，中键进入该用户，选择 `DENY ACCESS` 并确认。看到 `SAVED DENIED` 后回首页，A 再刷脸，应显示编号和 `DENIED`。
4. **删除 A。** 再进该用户的菜单，选择 `DELETE USER` 后按中键确认。回到首页，A 刷脸应显示 `UNKNOWN FACE`。
5. **断电恢复。** 登记另一人 B 并设为允许通行，看到 `USER SAVED` 后切断开发板电源。重新上电并等待电脑预览恢复，B 再刷脸应直接开门。也可以保留一名禁行用户，检查禁行权限是否一并恢复。

固件使用三档的 SFace 比对阈值。两名队员的实际识别表现需在演示光照、距离下测试。

## 重新编译

在 ESP-IDF 6.1.1 PowerShell 中运行。

```powershell
idf.py -C level4-face-management/firmware -D PROJECT_VER=1.1.0 build
.\.venv\Scripts\python.exe -m tools.flash --package level4-face-management/firmware/build/flasher_args.json --check
```
