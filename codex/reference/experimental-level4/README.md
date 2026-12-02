# 四档 v1.2.0 灰度实验版

此版本使用亮度数据生成黑白画面，并改为每帧一次发送 MJPEG 数据。实机曾出现首页能打开但没有视频画面的情况。控制台另有 **四档 · 彩色版 · v1.1.1** 和 **四档 · 彩色归档版 · v1.1.0**。[彩色版使用说明](../../level4-face-management/README.md)

如需重编实验包，在控制台项目的临时副本中使用 ESP-IDF 6.1.1 PowerShell。

```powershell
git apply reference/experimental-level4/gray-video.patch
idf.py -C level4-face-management/firmware -D PROJECT_VER=1.2.0 build
```
