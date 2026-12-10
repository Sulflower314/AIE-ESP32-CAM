"""Firmware wizard and Wi-Fi profiles for the Windows console."""

from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import PasswordDeleteError
from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFormLayout, QHBoxLayout,
    QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)
from serial.tools.list_ports import comports

from .console_language import bind, msg, tr
from .console_style import InlineChoices, Segments, LineEdit, ProgressBar, Toggle, button, label, note, panel, status
from .flash import (
    ARCHIVE, LEVEL4_ARCHIVE, LEVEL4_EXPERIMENT, LEVELS, ROOT,
    imported_firmware_level, read_app_version, read_images, validate_wifi,
)


RELEASE_NOTES = {
    2: "检测到人脸时开门，人员离开后关门。",
    3: "电脑比对本机名单，仅对授权用户开门。",
}
LEVEL4_RELEASE_NOTES = {
    "1.1.0": "四档最终版。RGB565 彩色预览，电脑负责人脸比对，板上 OLED 菜单管理人员并保存名单。",
    "1.1.1": "彩色版。管理结果页按中键恢复刷脸，按右键继续管理。",
    "1.1.2": "彩色版。授权人脸持续在场时保持开门，确认离场后关门。",
    "1.2.0": "灰度实验版。使用黑白预览降低编码开销，在当前开发板上出现过无画面。日常使用请选当前彩色版。",
}


def versioned_title(title, version):
    if not version:
        return title
    version = version if version.startswith(("v", "V")) else f"v{version}"
    return msg("{} · {}", title, version)


class FlashPage(QScrollArea):
    busy_changed = Signal(bool)
    finished_level = Signal(int)
    test_board = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.vault = WinVaultKeyring()
        self.vault.persist = "local machine"
        self.video_busy = False
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.process.started.connect(self.send_credentials)
        self.pending_credentials = b""
        self.flash_level = 3
        self.output = b""
        self.last_error = ""
        self.manual_retry = False
        self.waiting_for_reset = False

        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        content.setProperty("role", "workspace")
        self.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(16)
        layout.addWidget(label("固件烧录", "title"))

        columns = QHBoxLayout()
        columns.setAlignment(Qt.AlignmentFlag.AlignTop)
        columns.setSpacing(2)
        layout.addLayout(columns)
        rail, sequence = panel()
        columns.addWidget(rail, 4, Qt.AlignmentFlag.AlignTop)
        sequence.addWidget(label("写入流程", "section"))
        self.steps = [label("01   配置设备", "heading"), label("02   核对并写入", "heading")]
        for step in self.steps:
            sequence.addWidget(step)
        self.step_help = note()
        sequence.addWidget(self.step_help)
        pages = QVBoxLayout()
        pages.setAlignment(Qt.AlignmentFlag.AlignTop)
        columns.addLayout(pages, 7)
        self.config, setup = panel()
        setup.setAlignment(Qt.AlignmentFlag.AlignTop)
        pages.addWidget(self.config)
        setup.addWidget(label("设备与固件", "heading"))
        form = QFormLayout()
        form.setHorizontalSpacing(20)
        form.setVerticalSpacing(9)
        setup.addLayout(form)
        self.firmware = InlineChoices("选择固件", "选择固件")
        self.firmware_options = []
        self.release_notes = {ARCHIVE: "保留的三档原版固件，可用于回退。"}
        titles = {2: "二档 · 人脸检测", 3: "三档 · 身份门禁", 4: "四档 · 彩色版"}
        for level, title in titles.items():
            directory = ROOT / LEVELS[level] / "firmware/prebuilt"
            try:
                config, images = read_images(directory, False)
                version = read_app_version(images[config["app"]["offset"]])
            except (IndexError, KeyError, TypeError, OSError, ValueError):
                version = None
            self.firmware_options.append((versioned_title(msg(title), version), level))
            self.release_notes[level] = RELEASE_NOTES.get(level, LEVEL4_RELEASE_NOTES.get(version))
        if LEVEL4_ARCHIVE.is_file():
            self.firmware_options.append((versioned_title(msg("四档 · 彩色归档版"), "1.1.0"), LEVEL4_ARCHIVE))
            self.release_notes[LEVEL4_ARCHIVE] = LEVEL4_RELEASE_NOTES["1.1.0"]
        if LEVEL4_EXPERIMENT.is_file():
            self.firmware_options.append((versioned_title(msg("四档 · 灰度实验版"), "1.2.0"), LEVEL4_EXPERIMENT))
            self.release_notes[LEVEL4_EXPERIMENT] = LEVEL4_RELEASE_NOTES["1.2.0"]
        if ARCHIVE.is_file():
            self.firmware_options.append((msg("三档 · 原版 1.0"), ARCHIVE))
        level = settings.value("board/level", 3, type=int)
        self.firmware.replace_options(self.firmware_options, level if level in (2, 3, 4) else 3)
        self.firmware.changed.connect(self.update_controls)
        form.addRow(label("固件"), self.firmware)
        self.release_note = note()
        form.addRow("", self.release_note)
        form.addRow("", button("选择本地固件包", self.choose_package))
        self.port = InlineChoices("未发现串口", "选择串口")
        self.port.changed.connect(self.update_controls)
        port_row = QHBoxLayout()
        port_row.addWidget(self.port, 1)
        port_row.addWidget(button("刷新串口", self.refresh_ports))
        form.addRow(label("串口"), port_row)
        self.port_info = note("接入 CH340 后会自动检测。")
        form.addRow("", self.port_info)

        wifi_row = QHBoxLayout()
        self.wifi_summary = note("保留板上现有 Wi-Fi 配置")
        wifi_row.addWidget(self.wifi_summary, 1)
        self.change_wifi = button("更改", self.toggle_wifi)
        wifi_row.addWidget(self.change_wifi)
        form.addRow("Wi-Fi", wifi_row)
        self.wifi_detail = QWidget()
        wifi_form = QFormLayout(self.wifi_detail)
        wifi_form.setContentsMargins(0, 2, 0, 0)
        self.wifi_mode = Segments(("保留配置", "写入热点", "板载热点"))
        self.wifi_mode.changed.connect(self.change_wifi_mode)
        wifi_form.addRow(label("方式"), self.wifi_mode)
        self.station = QWidget()
        fields = QFormLayout(self.station)
        fields.setContentsMargins(0, 0, 0, 0)
        saved_row = QHBoxLayout()
        self.saved = InlineChoices("新增热点", "选择热点")
        self.saved.changed.connect(self.fill_profile)
        saved_row.addWidget(self.saved, 1)
        self.forget = button("忘记此热点", self.forget_profile, "danger")
        saved_row.addWidget(self.forget)
        fields.addRow(label("已保存热点"), saved_row)
        self.ssid = LineEdit()
        bind(self.ssid, "热点名称区分大小写", "setPlaceholderText")
        self.ssid.textChanged.connect(self.update_controls)
        fields.addRow(label("热点名称"), self.ssid)
        self.password = LineEdit()
        self.password.setEchoMode(LineEdit.EchoMode.Password)
        bind(self.password, "开放网络可留空", "setPlaceholderText")
        self.password.textChanged.connect(self.update_controls)
        password_row = QHBoxLayout()
        password_row.addWidget(self.password, 1)
        self.reveal = button("显示", self.toggle_password)
        password_row.addWidget(self.reveal)
        fields.addRow(label("密码"), password_row)
        remember_row = QHBoxLayout()
        self.remember = Toggle("在这台电脑上记住热点")
        self.remember.toggled.connect(self.update_controls)
        remember_row.addWidget(self.remember, 1)
        self.save_wifi = button("保存热点", self.save_profile)
        remember_row.addWidget(self.save_wifi)
        fields.addRow("", remember_row)
        self.wifi_info = note()
        fields.addRow("", self.wifi_info)
        wifi_form.addRow(self.station)
        form.addRow("", self.wifi_detail)
        self.wifi_detail.hide()
        self.next_button = button("核对写入配置  →", self.review, "primary")
        setup.addWidget(self.next_button, 0, Qt.AlignmentFlag.AlignRight)

        self.operation, job = panel()
        job.setAlignment(Qt.AlignmentFlag.AlignTop)
        pages.addWidget(self.operation)
        job.addWidget(label("核对写入配置", "heading"))
        self.summary = label()
        self.summary.setWordWrap(True)
        job.addWidget(self.summary)
        self.review_release_note = note()
        job.addWidget(self.review_release_note)
        self.wiring = note()
        job.addWidget(self.wiring)
        self.stage = note()
        job.addWidget(self.stage)
        self.stage.hide()
        self.bar = ProgressBar()
        self.bar.setTextVisible(False)
        job.addWidget(self.bar)
        self.bar.hide()
        actions = QHBoxLayout()
        self.back_button = button("返回配置", lambda: self.set_step(0))
        actions.addWidget(self.back_button)
        self.start_button = button("开始烧录", self.start, "primary")
        self.test_button = button("测试连接", self.test_board.emit)
        self.test_button.hide()
        self.logs_button = button("查看日志", self.toggle_logs)
        actions.addWidget(self.start_button)
        actions.addWidget(self.test_button)
        actions.addStretch()
        actions.addWidget(self.logs_button)
        job.addLayout(actions)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(250)
        self.logs.setFixedHeight(138)
        self.logs.hide()
        job.addWidget(self.logs)
        layout.addStretch(1)
        self.load_profiles()
        self.change_wifi_mode()
        self.refresh_ports()
        self.set_step(0)
        self.port_timer = QTimer(self)
        self.port_timer.setInterval(1500)
        self.port_timer.timeout.connect(self.detect_ports)

    def showEvent(self, event):
        super().showEvent(event)
        self.port_timer.start()

    def hideEvent(self, event):
        self.port_timer.stop()
        super().hideEvent(event)

    def detect_ports(self):
        if self.config.isVisible() and not self.busy:
            self.refresh_ports()

    def set_step(self, index):
        if self.busy:
            return
        self.config.setVisible(index == 0)
        self.operation.setVisible(index == 1)
        self.mask_password()
        for i, step in enumerate(self.steps):
            status(step, step._ui_strings["setText"], "active" if index == i else "")
        bind(self.step_help, "选择固件、USB 串口和板上的网络配置。" if index == 0 else
                               "确认右侧配置和接线后，点击开始烧录。")
        self.verticalScrollBar().setValue(0)
        if index == 0:
            self.manual_retry = False
            self.stage.hide()
            self.bar.hide()
            self.test_button.hide()
            self.logs.hide()
            bind(self.logs_button, "查看日志")
            bind(self.start_button, "开始烧录")

    def review(self):
        if self.video_busy or self.busy:
            return
        if not self.port.value:
            self.port_info.show()
            bind(self.port_info, "请连接开发板并选择串口，再核对写入配置。")
            self.port.setFocus()
            return
        if self.wifi_mode.group.checkedId() == 1:
            try:
                validate_wifi(self.ssid.text(), self.password.text())
            except ValueError as error:
                if self.wifi_detail.isHidden():
                    self.toggle_wifi()
                status(self.wifi_info, str(error), "bad")
                return
        self.set_step(1)
        self.start_button.setFocus()

    @property
    def busy(self):
        return self.process.state() != QProcess.ProcessState.NotRunning

    def set_video_busy(self, busy):
        self.video_busy = busy
        self.update_controls()

    def refresh_ports(self):
        selected = self.port.value
        try:
            ports = list(comports())
        except OSError:
            ports = []
        candidates = [p for p in ports if p.vid == 0x1A86 or "CH340" in (p.description or "").upper()]
        devices = {p.device for p in ports}
        preferred = selected if selected in devices else None
        if preferred is None and len(candidates) == 1:
            preferred = candidates[0].device
        choices = [(f"{p.device} · {p.description or 'USB'}", p.device) for p in sorted(ports)]
        if self.port.options == choices and self.port.value == preferred:
            return
        self.port.replace_options(choices, preferred)
        self.port_info.setVisible(not ports)
        self.update_controls()

    def toggle_wifi(self):
        show = self.wifi_detail.isHidden()
        self.wifi_detail.setVisible(show)
        bind(self.change_wifi, "收起" if show else "更改")
        if not show:
            self.mask_password()

    def toggle_password(self):
        if self.password.echoMode() == LineEdit.EchoMode.Normal:
            self.mask_password()
        else:
            self.password.setEchoMode(LineEdit.EchoMode.Normal)
            bind(self.reveal, "隐藏")

    def mask_password(self):
        self.password.setEchoMode(LineEdit.EchoMode.Password)
        bind(self.reveal, "显示")

    def change_wifi_mode(self):
        update_station = self.wifi_mode.group.checkedId() == 1
        self.station.setVisible(update_station)
        self.mask_password()
        if update_station and not self.ssid.text() and self.profiles():
            self.saved.choose(self.profiles()[0])
        self.update_controls()

    @staticmethod
    def key(ssid):
        return "AIE Door Wi-Fi " + sha256(ssid.encode("utf-8")).hexdigest()

    def profiles(self):
        return self.settings.value("wifi/networks", [], type=list)

    def load_profiles(self, chosen=""):
        choices = [("新增热点", ""), *((name, name) for name in self.profiles())]
        self.saved.replace_options(choices, chosen)
        self.forget.setEnabled(bool(self.saved.value))

    def fill_profile(self):
        ssid = self.saved.value or ""
        self.ssid.setText(ssid)
        self.mask_password()
        self.forget.setEnabled(bool(ssid))
        status(self.wifi_info, "")
        self.remember.setChecked(bool(ssid))
        self.password.clear()
        if ssid:
            try:
                stored = self.vault.get_password(self.key(ssid), "wifi")
                if stored is None:
                    raise ValueError("missing credential")
                self.password.setText(stored)
            except Exception:
                status(self.wifi_info, "无法读取已保存的密码，请重新输入。", "bad")

    def save_profile(self):
        ssid, password = self.ssid.text(), self.password.text()
        try:
            validate_wifi(ssid, password)
        except ValueError as error:
            status(self.wifi_info, str(error), "bad")
            return False
        try:
            self.vault.set_password(self.key(ssid), "wifi", password)
        except Exception:
            status(self.wifi_info, "Windows 凭据管理器暂时无法保存此热点。", "bad")
            return False
        names = [ssid, *(name for name in self.profiles() if name != ssid)]
        self.settings.setValue("wifi/networks", names)
        self.settings.sync()
        self.load_profiles(ssid)
        status(self.wifi_info, "已保存到这台电脑。", "good")
        return True

    def forget_profile(self):
        ssid = self.saved.value
        if not ssid:
            return
        try:
            self.vault.delete_password(self.key(ssid), "wifi")
        except PasswordDeleteError:
            pass
        except Exception:
            status(self.wifi_info, "无法删除此热点的 Windows 凭据。", "bad")
            return
        self.settings.setValue("wifi/networks", [name for name in self.profiles() if name != ssid])
        self.settings.sync()
        self.load_profiles()
        self.fill_profile()
        status(self.wifi_info, "已从这台电脑移除此热点。", "good")

    def update_controls(self):
        if not hasattr(self, "summary"):
            return
        mode = self.wifi_mode.group.checkedId()
        ssid = self.ssid.text()
        wifi = (msg("保留板上现有 Wi-Fi 配置"), msg("写入热点「{}」", ssid) if ssid else msg("待填写热点名称"),
                msg("恢复板载热点"))[mode]
        bind(self.wifi_summary, wifi)
        self.save_wifi.setEnabled(self.remember.isChecked() and bool(ssid))
        firmware = next(name for name, value in self.firmware.options if value == self.firmware.value)
        bind(self.summary, msg("固件档位     {}\n\nUSB 串口     {}\n\nWi-Fi         {}", firmware,
                               self.port.value or msg("待选串口"), wifi))
        explanation = self.release_notes.get(self.firmware.value)
        for widget in (self.release_note, self.review_release_note):
            bind(widget, explanation or "")
            widget.setVisible(bool(explanation))
        bind(self.wiring, "断电后，将 U0R 上的右键换成 CH340 的 TXD。关闭串口监视器，短接 IO0 到 GND 后上电。"
             if self.firmware.value in (4, LEVEL4_ARCHIVE, LEVEL4_EXPERIMENT) else "关闭串口监视器，短接 IO0 到 GND，再给开发板上电或重启。")
        self.next_button.setEnabled(bool(self.port.value) and not self.busy and not self.video_busy)
        if self.video_busy:
            bind(self.step_help, "摄像头任务正在运行。请先停止运行或结束登记，再继续烧录。")
        elif not self.busy:
            bind(self.step_help, "选择固件、USB 串口和板上的网络配置。" if not self.config.isHidden()
                                   else "确认右侧配置和接线后，点击开始烧录。")
        self.back_button.setEnabled(not self.busy)
        self.start_button.setEnabled(bool(self.port.value) and not self.busy and not self.video_busy)
        bind(self.start_button, "请先停止实时运行或登记。" if self.video_busy else "", "setToolTip")

    def toggle_logs(self):
        show = self.logs.isHidden()
        self.logs.setVisible(show)
        bind(self.logs_button, "收起日志" if show else "查看日志")

    def choose_package(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, tr("选择本地固件包"), "", "ESP32 (flasher_args.json flash_args)"
        )
        if not filename:
            return
        path = Path(filename).resolve()
        try:
            config, images = read_images(path.parent, (path.parent / "SHA256SUMS.txt").is_file(), path.name)
            version = read_app_version(images[config["app"]["offset"]])
        except (IndexError, KeyError, TypeError, OSError, ValueError) as error:
            status(self.step_help, msg("固件包读取失败：{}", str(error)), "bad")
            return
        options = list(self.firmware_options)
        if all(value != path for _, value in options):
            name = f"{config['app']['file']} · {path.parent}"
            options.append((versioned_title(name, version), path))
            if Path(config["app"]["file"]).name == "level4_face_management.bin":
                self.release_notes[path] = LEVEL4_RELEASE_NOTES.get(version)
        self.firmware.replace_options(options, path)
        self.update_controls()

    def start(self):
        port = self.port.value
        if not port or self.busy or self.video_busy:
            return
        mode = self.wifi_mode.group.checkedId()
        self.pending_credentials = b""
        if mode == 1:
            ssid, password = self.ssid.text(), self.password.text()
            try:
                validate_wifi(ssid, password)
            except ValueError as error:
                self.set_step(0)
                if self.wifi_detail.isHidden():
                    self.toggle_wifi()
                status(self.wifi_info, str(error), "bad")
                return
            if self.remember.isChecked() and not self.save_profile():
                self.set_step(0)
                if self.wifi_detail.isHidden():
                    self.toggle_wifi()
                return
            self.pending_credentials = json.dumps([ssid, password]).encode("utf-8") + b"\n"
        selected = self.firmware.value
        args = ["-Bu", str(Path(__file__).with_name("flash.py")), "--port", port]
        if isinstance(selected, int):
            self.flash_level = selected
            args.append(str(selected))
        else:
            self.flash_level = {ARCHIVE: 3, LEVEL4_ARCHIVE: 4, LEVEL4_EXPERIMENT: 4}.get(selected)
            if self.flash_level is None:
                try:
                    self.flash_level = imported_firmware_level(selected)
                except (IndexError, KeyError, TypeError, OSError, ValueError) as error:
                    self.pending_credentials = b""
                    status(self.stage, msg("固件包读取失败：{}", str(error)), "bad")
                    self.stage.show()
                    return
            args.extend(["--package", str(selected)])
        if mode:
            args.append("--wifi-stdin" if mode == 1 else "--use-ap")
        self.waiting_for_reset = self.manual_retry
        self.manual_retry = False
        if self.waiting_for_reset:
            args.append("--manual-reset")
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        self.process.setProcessEnvironment(env)
        self.output, self.last_error = b"", ""
        self.logs.clear()
        self.test_button.hide()
        self.mask_password()
        self.config.setEnabled(False)
        self.start_button.setEnabled(False)
        self.back_button.setEnabled(False)
        bind(self.start_button, "烧录中…")
        self.stage.show()
        status(self.stage, "校验固件文件…")
        self.bar.setRange(0, 0)
        self.bar.show()
        python = Path(sys.executable)
        if python.name.lower() == "pythonw.exe":
            python = python.with_name("python.exe")
        self.process.start(str(python), args)
        self.busy_changed.emit(True)

    def send_credentials(self):
        if self.pending_credentials:
            self.process.write(self.pending_credentials)
        self.pending_credentials = b""
        self.process.closeWriteChannel()

    def read_output(self):
        self.output += bytes(self.process.readAllStandardOutput())
        lines = re.split(rb"[\r\n]+", self.output)
        self.output = lines.pop()
        for line in lines:
            self.log_line(line.decode("utf-8", errors="replace"))

    def log_line(self, line):
        line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line).strip()
        if not line:
            return
        if line == "FLASH_WAIT_RESET":
            status(self.stage, "请保持 IO0 接地，现在按一下开发板的 RST。")
            return
        if line.startswith("FLASH_CONNECT "):
            if self.waiting_for_reset:
                status(self.stage, "请保持 IO0 接地，现在按一下开发板的 RST。")
            else:
                status(self.stage, msg("正在连接 {}…", line.split(maxsplit=1)[1]))
            return
        self.logs.appendPlainText(line)
        lower = line.lower()
        if any(word in lower for word in ("access is denied", "permissionerror", "could not open", "could not find", "port is busy")):
            self.last_error = "无法打开串口。关闭串口监视器，或刷新后重选串口。"
        elif "no serial data received" in lower:
            self.manual_retry = True
            self.last_error = "ESP32 没有回复。可用下方按钮，等提示后再按开发板 RST。"
        elif "wrong boot mode" in lower:
            self.manual_retry = True
            self.last_error = "无法进入下载模式。短接 IO0 到 GND 后重启，再试一次。"
        elif "failed to connect" in lower:
            self.last_error = "串口握手失败。具体报错见下方日志。"
        elif "无法生成" in line:
            self.last_error = line
        match = re.search(r"\b(\d+(?:\.\d+)?)\s*%", line)
        if lower.startswith("connected to esp32"):
            self.manual_retry = False
            self.last_error = ""
            status(self.stage, "已连接 ESP32，准备写入固件…")
        elif match and "writing" in lower:
            value = min(100, int(float(match[1])))
            self.bar.setRange(0, 100)
            self.bar.setValue(value)
            status(self.stage, msg("正在写入当前分区  {}%", value))
        elif "hash of data verified" in lower or "verifying written" in lower:
            self.bar.setRange(0, 0)
            status(self.stage, "校验已写入的数据…")

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.last_error = "无法启动烧录工具。请检查项目 Python 环境。"
            self.finished(1, QProcess.ExitStatus.NormalExit)

    def finished(self, code, exit_status):
        self.read_output()
        if self.output:
            self.log_line(self.output.decode("utf-8", errors="replace"))
        self.pending_credentials = b""
        self.config.setEnabled(True)
        self.busy_changed.emit(False)
        self.update_controls()
        success = code == 0 and exit_status == QProcess.ExitStatus.NormalExit
        if success:
            bind(self.start_button, "开始烧录")
            self.bar.setRange(0, 100)
            self.bar.setValue(100)
            status(self.stage, "烧录完成。断电拔掉 IO0 短接线，将 U0R 上的 TXD 换回右键，然后上电。"
                   if self.flash_level == 4 else "烧录完成。取下 IO0 短接线并重启开发板，再测试连接。", "good")
            self.test_button.show()
            if self.flash_level is not None:
                self.finished_level.emit(self.flash_level)
        else:
            bind(self.start_button, "手动复位烧录" if self.manual_retry else "重试烧录")
            self.bar.hide()
            self.logs.show()
            bind(self.logs_button, "收起日志")
            status(self.stage, self.last_error or "烧录失败。请查看日志后重试。", "bad")
