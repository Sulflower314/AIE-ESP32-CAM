# 四档彩色 v1.1.0 归档

这里保存升级前的完整彩色烧录包，包括原版引导程序、分区表、应用镜像及 SHA-256 清单。[烧录清单](flasher_args.json) · [SHA-256 校验值](SHA256SUMS.txt)

在控制台的 **固件烧录** 中选择 **四档 · 彩色归档版 · v1.1.0** 即可回退。此版本管理结果页显示 `M OK R BACK`。按右键进入管理菜单，再按右键回首页刷脸。新版电脑端的多人同框提示和登记画质筛选同样适用。[四档操作说明](../../level4-face-management/README.md)

在项目根目录运行以下命令可离线校验归档。

```powershell
.\.venv\Scripts\python.exe -m tools.flash --package reference/legacy-level4/flasher_args.json --check
```
