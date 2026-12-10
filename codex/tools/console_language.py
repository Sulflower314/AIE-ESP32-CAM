"""Live interface translations. User-entered values remain literal format arguments."""

from dataclasses import dataclass
from PySide6.QtCore import QObject

language = "zh"

EN = {
    "ESP32-CAM 门禁控制台": "ESP32-CAM Console", "门禁控制台": "Access Console",
    "实时运行": "Monitor", "人员管理": "People", "固件烧录": "Firmware",
    "设备连接": "Connection", "设备地址": "Device address", "设备 IP 或 URL": "Device IP or URL",
    "测试连接": "Test connection", "●  待连接": "●  Offline",
    "填写 OLED 上的 IP": "Enter the OLED address", "切换连接": "Switch connection",
    "●  正在切换连接…": "●  Switching connection…",
    "系统总开关": "System power", "运行开关": "Run system", "系统待机": "Standby",
    "运行模式": "Operating mode", "人脸检测": "Detection", "身份门禁": "Access control",
    "现场管理": "On-device access",
    "画面": "Camera", "记录": "Events", "日志": "Log", "监看内容": "Monitor view",
    "待机": "Idle", "摄像头待机": "Camera on standby", "本次进场记录": "Entry events",
    "本次运行还没有进场记录。": "No entries in this session.", "本次运行记录": "Session events",
    "连接和运行日志将显示在这里。": "Connection and runtime messages appear here.",
    "等待运行": "Ready to start", "连接 ESP32-CAM 所在网络后，打开左侧运行开关。": "Join the camera’s network, then switch on the system.",
    "搭配二档固件，检测到人脸时开门。": "Level 2 firmware opens the door when a face appears.",
    "搭配三档固件，仅为获准人员开门。": "Level 3 firmware admits enrolled people with access.",
    "搭配四档固件，在 OLED 菜单管理人员。": "Use the OLED menu to manage users with Level 4 firmware.",
    "当前检测": "Presence", "当前识别": "Recognition", "正在停止": "Stopping",
    "登记采集中": "Enrolling", "固件烧录中": "Flashing firmware", "停止运行": "Stop system",
    "开启当前运行模式": "Start the selected mode", "暂停并登记": "Pause and enroll", "开始采集": "Start capture",
    "●  请输入有效的设备 IP 或 URL": "●  Enter a valid device address", "●  正在测试连接…": "●  Testing…",
    "●  摄像头已连接": "●  Connected", "连接成功，可以开始运行。": "Connected. The system is ready to start.",
    "摄像头测试通过": "Camera test passed", "●  暂时无法连接": "●  Unreachable",
    "摄像头及四档控制测试通过": "Camera and Level 4 controls responded",
    "视频已连通，四档控制未响应。请确认板上已烧录新版四档固件。": "Video is available. Level 4 controls did not respond. Check the firmware version.",
    "请核对 OLED 上的 IP，并确认电脑和设备在同一网络。": "Check the OLED address and connect both devices to the same network.",
    "等待画面": "Waiting for video", "正在启动…": "Starting…", "●  正在连接摄像头…": "●  Connecting…",
    "连接设备并加载识别模型。": "Connecting and loading the recognition models.",
    "正在启动摄像头…": "Starting camera…", "正在启动": "Starting", "启动{} · {}": "Started {} · {}",
    "请保持稳定 {}。": "Hold still for {}.", "已采集 {} / {} 帧": "Captured {} / {} frames",
    "等待分析": "Awaiting analysis", "系统运行中": "System active", "等待摄像头": "Waiting for camera",
    "正在运行": "Live", "连接中": "Connecting", "视频来源  ·  {}": "Video source · {}",
    "正在运行 · {} 帧/秒": "Live · {} fps",
    "正在重连 {}。可在「设备连接」填入 OLED 上的 IP。": "Reconnecting to {}. To update the IP, enter the OLED address under Connection.",
    "采集失败。请检查摄像头连接后重试。": "Capture failed. Check the camera and retry.",
    "运行失败。打开「日志」查看原因后重试。": "Run failed. Open the log for details, then retry.",
    "●  运行失败": "●  Run failed", "●  摄像头已释放": "●  Disconnected", "已停止": "Stopped",
    "已停止运行，可以重新启动或登记人脸。": "Stopped. Restart the system or enroll someone.",
    "已停止四档运行。": "Level 4 stopped.",
    "已释放视频连接": "Video connection released", "返回名单": "Back to people",
    "登记成功。": "Enrollment saved.", "人脸登记成功": "Face enrolled", "已取消登记。": "Enrollment canceled.",
    "三档门禁人员": "Level 3 access registry", "登记人脸": "Enroll a face", "更多": "More",
    "板载人员": "Board users", "板端登记": "Board enrollment", "打开实时运行": "Open monitor",
    "用 OLED 菜单登记、删除或修改通行权限。保存后名单会自动同步。": "Use the OLED menu to enroll someone, remove a user or change access. The list syncs after each save.",
    "开启四档实时运行后同步名单。": "Start Level 4 monitoring to sync the user list.",
    "已同步 {} 人": "{} users synced", "已同步板载名单 · {} 人": "Synced board registry · {} users",
    "等待四档控制": "Waiting for Level 4", "正在同步板载名单": "Syncing board users",
    "OLED 菜单已打开": "OLED menu open",
    "清空人脸库": "Clear registry", "编号": "ID", "姓名": "Name", "通行权限": "Access",
    "删除人员": "Remove person", "切换右侧开关可直接修改通行权限。": "Use the switch beside a name to change access.",
    "人脸库为空，可以登记第一位人员。": "No one is enrolled yet.", "无法读取人脸库。{}": "Could not read the registry. {}",
    "允许通行": "Allowed", "禁止通行": "Denied", "未登记": "Unregistered", "检测到人脸": "Face present",
    "无人入镜": "No face", "正在分析": "Analyzing", "{}的通行权限": "Access for {}",
    "正在识别": "Recognizing", "请逐人通行": "One person at a time",
    "已登记 {} / {} 人 · 三档门禁": "{} / {} enrolled · Level 3", "操作失败。{}": "Operation failed. {}",
    "权限保存失败。{}": "Could not save access. {}", "已更新「{}」的通行权限。": "Updated access for {}.",
    "确认删除": "Confirm removal", "取消": "Cancel", "删除「{}」的人脸和通行权限？": "Remove the face and permissions for {}?",
    "人员已删除。": "Person removed.", "清空人脸库将删除本机登记的 {} 人。确定清空？": "Remove all {} people from this computer’s registry?",
    "人脸库已清空。": "Registry cleared.", "开始采集后显示取景框": "Start capture to see the framing guide",
    "人员信息": "Person details", "输入显示姓名": "Display name", "权限": "Access",
    "请准备让一张完整人脸入镜。": "Position one full face within the guide.", "请输入姓名。": "Enter a name.",
    "此编号已被使用。返回名单后重新登记。": "This ID is taken. Return to the registry and try again.",
    "取消登记": "Cancel enrollment", "正在暂停运行，等待摄像头释放…": "Pausing the system and releasing the camera…",
    "正在连接摄像头…": "Connecting to the camera…", "正在取消采集…": "Canceling capture…",
    "●  请在烧录完成后关闭窗口": "●  Wait for flashing to finish", "●  正在释放摄像头…": "●  Releasing camera…",
    "控制台已在运行，请切回现有窗口。": "The console is already running. Switch to its window.",
    "控制台无法启动。\n{}": "The console could not start.\n{}", "摄像头实时预览": "Camera preview",
    "摄像头预览": "Camera preview", "写入流程": "Flash workflow", "01   配置设备": "01   Configure",
    "02   核对并写入": "02   Review and flash", "设备与固件": "Device setup",
    "二档 · 人脸检测": "Level 2 · Detection", "三档 · 身份门禁": "Level 3 · Access",
    "四档 · 彩色版": "Level 4 · Color",
    "四档 · 彩色归档版": "Level 4 · Archived color release",
    "四档 · 灰度实验版": "Level 4 · Grayscale experiment",
    "检测到人脸时开门，人员离开后关门。": "Opens when a face appears and closes when the person leaves.",
    "电脑比对本机名单，仅对授权用户开门。": "Matches against the PC registry and admits authorized users.",
    "四档最终版。RGB565 彩色预览，电脑负责人脸比对，板上 OLED 菜单管理人员并保存名单。":
        "Final Level 4 release with RGB565 color video. Match faces on the PC and manage and save users with the board OLED menu.",
    "彩色版。管理结果页按中键恢复刷脸，按右键继续管理。":
        "Color release. From a management result, press the middle button to resume recognition or the right button to manage users.",
    "彩色版。授权人脸持续在场时保持开门，确认离场后关门。":
        "Color release. The door stays open while an authorized face is detected and closes when departure is confirmed.",
    "灰度实验版。使用黑白预览降低编码开销，在当前开发板上出现过无画面。日常使用请选当前彩色版。":
        "Experimental grayscale video reduces encoding work. This board has shown no video with this build. Choose the current color release for regular use.",
    "保留的三档原版固件，可用于回退。": "Archived original Level 3 firmware for rollback.",
    "固件": "Firmware", "刷新串口": "Refresh", "串口": "USB port", "未发现串口": "No ports found",
    "选择串口": "Choose a port", "保留板上现有 Wi-Fi 配置": "Keep current Wi-Fi",
    "更改": "Edit", "收起": "Collapse", "保留配置": "Keep Wi-Fi", "写入热点": "Set network",
    "板载热点": "Board AP", "方式": "Mode", "忘记此热点": "Forget", "已保存热点": "Saved networks",
    "热点名称区分大小写": "Case-sensitive network name", "热点名称": "Network name", "开放网络可留空": "Leave empty for an open network",
    "显示": "Show", "隐藏": "Hide", "密码": "Password", "在这台电脑上记住热点": "Remember network",
    "保存热点": "Save", "核对写入配置  →": "Review settings  →", "核对写入配置": "Review settings",
    "关闭串口监视器，短接 IO0 到 GND，再给开发板上电或重启。": "Close serial monitors, connect IO0 to GND, then power on or reset the board.",
    "断电后，将 U0R 上的右键换成 CH340 的 TXD。关闭串口监视器，短接 IO0 到 GND 后上电。": "With power off, replace the right button on U0R with CH340 TXD. Close serial monitors, connect IO0 to GND, then power on.",
    "返回配置": "Back", "开始烧录": "Flash firmware", "查看日志": "Show log", "收起日志": "Hide log",
    "选择固件": "Select firmware", "三档 · 原版 1.0": "Level 3 · Original 1.0",
    "选择本地固件包": "Choose local firmware",
    "固件包读取失败：{}": "Could not read firmware package: {}",
    "选择固件、USB 串口和板上的网络配置。": "Choose firmware, USB port and network settings.",
    "确认右侧配置和接线后，点击开始烧录。": "Check the settings and wiring, then start flashing.",
    "请连接开发板并选择串口，再核对写入配置。": "Connect the board and choose a port to continue.",
    "接入 CH340 后会自动检测。": "Connect the CH340 to detect it automatically.", "新增热点": "New network", "选择热点": "Choose network",
    "无法读取已保存的密码，请重新输入。": "Could not read the saved password. Enter it again.",
    "Windows 凭据管理器暂时无法保存此热点。": "Windows Credential Manager could not save this network.",
    "已保存到这台电脑。": "Saved on this computer.", "无法删除此热点的 Windows 凭据。": "Could not remove this Windows credential.",
    "已从这台电脑移除此热点。": "Network removed from this computer.", "写入热点「{}」": "Use network “{}”",
    "待填写热点名称": "Network name required", "恢复板载热点": "Restore board AP", "待选串口": "Choose a port",
    "固件档位     {}\n\nUSB 串口     {}\n\nWi-Fi         {}": "Firmware     {}\n\nUSB port     {}\n\nWi-Fi          {}",
    "摄像头任务正在运行。请先停止运行或结束登记，再继续烧录。": "Stop the camera or finish enrollment before flashing.",
    "请先停止实时运行或登记。": "Stop the camera or enrollment first.", "烧录中…": "Flashing…",
    "校验固件文件…": "Checking firmware files…", "正在连接 {}…": "Connecting to {}…",
    "无法打开串口。关闭串口监视器，或刷新后重选串口。": "Could not open the port. Close the serial monitor or refresh the port list.",
    "ESP32 没有回复。可用下方按钮，等提示后再按开发板 RST。": "The ESP32 did not respond. Use the button below, then press RST when prompted.",
    "请保持 IO0 接地，现在按一下开发板的 RST。": "Keep IO0 connected to GND and press RST now.",
    "手动复位烧录": "Flash with manual reset",
    "已连接 ESP32，准备写入固件…": "Connected to the ESP32. Preparing to write…",
    "无法进入下载模式。短接 IO0 到 GND 后重启，再试一次。": "Download mode unavailable. Connect IO0 to GND, reset, then retry.",
    "串口握手失败。具体报错见下方日志。": "Serial handshake failed. See the log below.",
    "正在写入当前分区  {}%": "Writing partition · {}%", "校验已写入的数据…": "Verifying written data…",
    "无法启动烧录工具。请检查项目 Python 环境。": "Could not start the flasher. Check the project’s Python environment.",
    "重试烧录": "Retry", "烧录完成。取下 IO0 短接线并重启开发板，再测试连接。": "Flash complete. Disconnect IO0 from GND, restart the board and test the connection.",
    "烧录完成。断电拔掉 IO0 短接线，将 U0R 上的 TXD 换回右键，然后上电。": "Flash complete. Power off, remove the IO0 jumper, replace TXD on U0R with the right button, then power on.",
    "烧录失败。请查看日志后重试。": "Flash failed. Check the log and retry.",
    "等待摄像头画面": "Waiting for video", "视频连接中断 · 正在重连": "Video lost · reconnecting",
    "画面超时 · 等待恢复": "Video paused · waiting", "请将人脸移入取景框。": "Center your face in the guide.",
    "请让画面中只留一张人脸。": "Only one face should be in view.", "请稍微后退。": "Move back slightly.",
    "面部偏暗，请面向光源。": "Your face is too dark. Turn toward the light.",
    "人脸画面模糊，请保持稳定。": "Your face looks blurred. Hold still.",
    "请将整张人脸放进取景框。": "Fit your whole face inside the guide.", "请稍微靠近摄像头。": "Move closer.",
    "正在采集，请保持稳定。": "Capturing. Hold still.", "采集完成，正在保存。": "Capture complete. Saving…",
    "请保持人脸稳定。": "Hold your face steady.", "等待开发板保存。": "Waiting for the board to save.",
    "设备未返回有效的摄像头画面。": "The device did not return a valid frame.",
    "热点名称需为 1–32 字节。": "Network names must be 1–32 bytes.",
    "热点密码需为 8–63 字节。开放网络可留空。": "Use an 8–63 byte password, or leave it empty for an open network.",
    "无法生成 Wi-Fi 配置镜像。请检查控制台依赖和热点设置。": "Could not create the Wi-Fi image. Check the dependencies and network settings.",
}


@dataclass(frozen=True)
class Message:
    source: str
    args: tuple


def msg(source, *args):
    return Message(source, args)


def tr(source):
    if isinstance(source, Message):
        template = tr(source.source)
        return template.format(*(tr(v) if isinstance(v, Message) else v for v in source.args))
    return EN.get(source, source) if language == "en" else source


def bind(widget, source, setter="setText"):
    if not hasattr(widget, "_ui_strings"):
        widget._ui_strings = {}
    widget._ui_strings[setter] = source
    getattr(widget, setter)(tr(source))


def retranslate(root):
    for obj in [root, *root.findChildren(QObject)]:
        for setter, source in getattr(obj, "_ui_strings", {}).items():
            getattr(obj, setter)(tr(source))
