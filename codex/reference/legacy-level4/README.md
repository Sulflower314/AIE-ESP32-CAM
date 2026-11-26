# 四档 v1.1.0 彩色回退

在控制台 **固件烧录** 中选择 **四档 · 彩色回退 · v1.1.0**。调试时可以用它对照 v1.2.0 灰度版的出图表现。

这份镜像用 ESP-IDF 6.1.1 重编译。它恢复了 v1.1.0 的 RGB565 摄像头采集和原来的 MJPEG 编码与分段发送。控制协议及用户数据分区与 v1.2.0 相同。

如需重新编译，在控制台项目的临时副本中使用 ESP-IDF 6.1.1 PowerShell。

```powershell
git apply reference/legacy-level4/rgb565.patch
idf.py -C level4-face-management/firmware -D PROJECT_VER=1.1.0 build
```
