"""ESP32-CAM gate console for Windows."""

import ctypes
import os
import sys
from datetime import datetime

from PySide6.QtCore import QSettings, QSharedMemory, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QListWidget,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QStackedWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from shared.pc.live_camera import board_stream
from . import console_language as i18n
from .console_flash import FlashPage
from .console_language import bind, msg, tr
from .console_style import (
    LineEdit, ProgressBar, Segments, Toggle, VideoView, apply_console_style, button, label, note, panel, status,
    load_console_fonts,
)
from .console_video import ConnectionProbe, ENROLL_STATES, STREAM_STATES, VideoJob, enroll, face_store

DEFAULT_IP = "192.168.4.1"
OUTCOMES = {
    "AUTHORIZED": ("允许通行", "good"),
    "REGISTERED / NO ACCESS": ("禁止通行", "bad"),
    "UNREGISTERED": ("未登记", ""),
    "FACE PRESENT": ("检测到人脸", "good"),
    "NO FACE": ("无人入镜", ""),
    "SCANNING": ("正在分析", ""),
    "RECOGNIZING": ("正在识别", "wait"),
    "ONE FACE AT A TIME": ("请逐人通行", "wait"),
    "WAITING FOR LEVEL 4 BOARD": ("等待四档控制", "wait"),
    "SYNCING USERS": ("正在同步板载名单", "wait"),
    "OLED MENU": ("OLED 菜单已打开", ""),
}
EVENT_STATES = {"AUTHORIZED", "REGISTERED / NO ACCESS", "UNREGISTERED", "FACE PRESENT"}


class Console(QMainWindow):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        i18n.language = "en" if settings.value("ui/language") == "en" else "zh"
        apply_console_style(QApplication.instance())
        self.store = face_store.FaceStore()
        self.job = None
        self.probe = None
        self.closing = False
        self.pending_registration = None
        self.resume_live = None
        self.last_event = None
        self.last_state = None
        self.job_error = ""

        bind(self, "ESP32-CAM 门禁控制台", "setWindowTitle")
        self.resize(1180, 780)
        self.setMinimumSize(950, 640)
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        workspace = QWidget()
        workspace.setMaximumWidth(1128)
        outer.addStretch(1)
        outer.addWidget(workspace, 1128)
        outer.addStretch(1)
        shell = QVBoxLayout(workspace)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        header, header_layout = panel("header")
        shell.addWidget(header)
        top = QGridLayout()
        top.setContentsMargins(24, 16, 24, 8)
        top.setSpacing(8)
        header_layout.addLayout(top)
        brand = QVBoxLayout()
        brand.setSpacing(2)
        brand.addWidget(label("ESP32-CAM 门禁控制台", "brand"))
        self.connection_state = label("●  待连接", "muted")
        brand.addWidget(self.connection_state)
        top.addLayout(brand, 0, 0)
        self.navigation = Segments(("实时运行", "人员管理", "固件烧录"), sliding=True)
        self.navigation.changed.connect(self.show_page)
        self.nav = self.navigation.group.buttons()
        for index, item in enumerate(self.nav, 1):
            shortcut = QShortcut(QKeySequence(f"Alt+{index}"), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(item.click)
        top.addWidget(self.navigation, 0, 1)
        actions = QHBoxLayout()
        actions.addStretch()
        self.language_picker = Segments(("中文", "English"), int(i18n.language == "en"))
        self.language_picker.setAccessibleName("界面语言 / Language")
        self.language_picker.changed.connect(self.change_language)
        actions.addWidget(self.language_picker)
        self.device_button = button("设备连接", self.toggle_connection)
        self.device_button.setCheckable(True)
        actions.addWidget(self.device_button)
        top.addLayout(actions, 0, 2)
        top.setColumnStretch(0, 1)
        top.setColumnStretch(2, 1)
        self.device_settings = QWidget()
        connection = QHBoxLayout(self.device_settings)
        connection.setContentsMargins(24, 0, 24, 0)
        connection.addStretch()
        connection.addWidget(label("设备地址", "muted"))
        self.address = LineEdit(settings.value("board/address", DEFAULT_IP, type=str))
        bind(self.address, "填写 OLED 上的 IP", "setPlaceholderText")
        bind(self.address, "设备 IP 或 URL", "setAccessibleName")
        self.address.setFixedWidth(205)
        self.address.textChanged.connect(self.address_changed)
        self.address.returnPressed.connect(self.test_connection)
        connection.addWidget(self.address)
        self.test_button = button("测试连接", self.test_connection)
        connection.addWidget(self.test_button)
        header_layout.addWidget(self.device_settings)
        header_layout.setSpacing(0)
        self.device_settings.hide()

        content = QVBoxLayout()
        content.setContentsMargins(24, 8, 24, 16)
        content.setSpacing(16)
        shell.addLayout(content, 1)
        self.pages = QStackedWidget()
        content.addWidget(self.pages, 1)
        self.pages.addWidget(self.make_live())
        self.pages.addWidget(self.make_people())
        self.flash = FlashPage(settings)
        self.flash.busy_changed.connect(self.sync_actions)
        self.flash.finished_level.connect(self.flash_finished)
        self.flash.test_board.connect(self.test_after_flash)
        self.pages.addWidget(self.flash)
        self.show_page(0)
        self.sync_actions()

    def change_language(self, index):
        language = ("zh", "en")[index]
        if language == i18n.language:
            return
        self.setUpdatesEnabled(False)
        try:
            i18n.language = language
            self.settings.setValue("ui/language", language)
            self.settings.sync()
            apply_console_style(QApplication.instance())
            i18n.retranslate(self)
            self.translate_headers()
            self.flash.update_controls()
            self.video.update()
            self.enroll_video.update()
        finally:
            self.setUpdatesEnabled(True)

    def show_page(self, index):
        self.pages.setCurrentIndex(index)
        self.navigation.select(index)
        if index == 2:
            self.flash.mask_password()
            if not self.flash.busy and not self.flash.config.isHidden():
                self.flash.refresh_ports()
        else:
            self.flash.mask_password()
        if index == 1 and self.level != 4 and self.people.currentIndex() == 0:
            self.refresh_people()

    def address_changed(self):
        if self.job is None and self.probe is None:
            status(self.connection_state, "●  待连接")
        self.sync_connection_controls()

    def toggle_connection(self, expanded):
        self.device_settings.setVisible(expanded)
        if expanded and self.address.isEnabled():
            self.address.setFocus()
            self.address.selectAll()

    def make_live(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label("实时运行", "title"))

        columns = QHBoxLayout()
        columns.setSpacing(2)
        layout.addLayout(columns, 1)
        left = QVBoxLayout()
        left.setSpacing(0)
        columns.addLayout(left, 4)
        control_panel, control = panel()
        left.addWidget(control_panel, 3)
        control.addWidget(label("系统总开关", "section"))
        control.addStretch(1)
        self.run_button = Toggle("", master=True)
        bind(self.run_button, "运行开关", "setAccessibleName")
        self.run_button.clicked.connect(self.toggle_live)
        control.addWidget(self.run_button, 0, Qt.AlignmentFlag.AlignCenter)
        self.power_state = label("系统待机", "power")
        self.power_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        control.addWidget(self.power_state)
        control.addStretch(1)
        modes_panel, modes = panel()
        left.addWidget(modes_panel, 2)
        modes.addWidget(label("运行模式", "section"))
        saved_mode = self.settings.value("board/level", 3, type=int)
        self.mode = Segments(("人脸检测", "身份门禁", "现场管理"), saved_mode - 2 if saved_mode in (2, 3, 4) else 1)
        bind(self.mode, "运行模式", "setAccessibleName")
        self.mode.changed.connect(self.mode_changed)
        modes.addWidget(self.mode)
        self.mode_hint = note()
        modes.addWidget(self.mode_hint)
        modes.addStretch(1)
        camera_panel, camera = panel()
        columns.addWidget(camera_panel, 7)
        row = QHBoxLayout()
        self.monitor_tabs = Segments(("画面", "记录", "日志"))
        bind(self.monitor_tabs, "监看内容", "setAccessibleName")
        row.addWidget(self.monitor_tabs)
        row.addStretch()
        self.video_state = label("待机", "muted")
        row.addWidget(self.video_state)
        camera.addLayout(row)
        self.monitor = QStackedWidget()
        self.monitor_tabs.changed.connect(self.monitor.setCurrentIndex)
        camera.addWidget(self.monitor, 1)
        self.video = VideoView("摄像头待机")
        self.monitor.addWidget(self.video)
        events = QWidget()
        event_layout = QVBoxLayout(events)
        event_layout.addWidget(label("本次进场记录", "heading"))
        self.empty_records = note("本次运行还没有进场记录。")
        event_layout.addWidget(self.empty_records)
        self.records = QListWidget()
        bind(self.records, "本次运行记录", "setAccessibleName")
        event_layout.addWidget(self.records, 1)
        self.monitor.addWidget(events)
        self.live_logs = QPlainTextEdit()
        self.live_logs.setReadOnly(True)
        self.live_logs.setMaximumBlockCount(200)
        bind(self.live_logs, "连接和运行日志将显示在这里。", "setPlaceholderText")
        self.monitor.addWidget(self.live_logs)
        self.result_heading = label("", "section")
        camera.addWidget(self.result_heading)
        result_row = QHBoxLayout()
        self.identity = label("等待运行", "result")
        self.identity.setWordWrap(True)
        result_row.addWidget(self.identity, 1)
        self.outcome = note()
        self.outcome.setWordWrap(False)
        result_row.addWidget(self.outcome)
        camera.addLayout(result_row)
        self.live_info = note("连接 ESP32-CAM 所在网络后，打开左侧运行开关。")
        camera.addWidget(self.live_info)
        self.mode_changed()
        return page

    @property
    def level(self):
        return self.mode.group.checkedId() + 2

    def mode_changed(self):
        mark_mode = self.level
        hints = {
            2: "搭配二档固件，检测到人脸时开门。",
            3: "搭配三档固件，仅为获准人员开门。",
            4: "搭配四档固件，在 OLED 菜单管理人员。",
        }
        bind(self.mode_hint, hints[mark_mode])
        bind(self.result_heading, "当前检测" if mark_mode == 2 else "当前识别")
        if hasattr(self, "people"):
            if mark_mode == 4:
                self.people.setCurrentWidget(self.board_people)
            elif self.people.currentWidget() == self.board_people:
                self.people.setCurrentIndex(0)
        if hasattr(self, "flash"):
            self.sync_actions()

    def log(self, text):
        self.live_logs.appendPlainText(f"{datetime.now():%H:%M:%S}  {tr(text)}")

    def sync_connection_controls(self):
        job = self.job
        address = self.address.text().strip()
        editable = not (self.closing or self.flash.busy or self.probe or
                        (job and (job.registration is not None or job.isInterruptionRequested())))
        self.address.setEnabled(editable)
        bind(self.test_button, "切换连接" if job and job.registration is None else "测试连接")
        self.test_button.setEnabled(editable and bool(address) and (job is None or address != job.address))

    def sync_actions(self, *_):
        video_busy = self.job is not None or self.probe is not None
        flash_busy = self.flash.busy
        running = self.job is not None and self.job.registration is None
        self.sync_connection_controls()
        self.mode.setEnabled(not video_busy and not flash_busy)
        stopping = running and self.job.isInterruptionRequested()
        can_stop = running and not stopping
        self.run_button.setEnabled(can_stop or (not video_busy and not flash_busy))
        self.run_button.setChecked(running and not stopping)
        if not running or stopping:
            state = "正在停止" if stopping else "登记采集中" if self.job else "固件烧录中" if flash_busy else "系统待机"
            status(self.power_state, state)
        bind(self.run_button, "停止运行" if running else "开启当前运行模式", "setToolTip")
        self.flash.set_video_busy(video_busy)
        can_register = self.level != 4 and self.available_id is not None and not flash_busy and self.probe is None
        self.enroll_button.setEnabled(can_register and (self.job is None or can_stop))
        self.capture_button.setEnabled(self.level != 4 and not flash_busy and self.probe is None and
                                       (self.job is None or can_stop) and not self.pending_registration)
        bind(self.capture_button, "暂停并登记" if can_stop else "开始采集")

    def validated_address(self):
        address = self.address.text().strip()
        try:
            board_stream(address)
        except ValueError:
            status(self.connection_state, "●  请输入有效的设备 IP 或 URL", "bad")
            self.device_button.setChecked(True)
            self.toggle_connection(True)
            return None
        return address

    def test_connection(self):
        if not self.test_button.isEnabled():
            return
        address = self.validated_address()
        if address is None:
            return
        if self.job:
            self.resume_live = address, self.job.mode
            self.job.requestInterruption()
            status(self.connection_state, "●  正在切换连接…", "wait")
            self.sync_actions()
            return
        status(self.connection_state, "●  正在测试连接…", "wait")
        self.probe = ConnectionProbe(address, self, level=self.level)
        self.probe.result.connect(self.probe_result)
        self.probe.finished.connect(self.probe_finished)
        self.probe.start()
        self.sync_actions()

    def probe_result(self, ok, message):
        if ok:
            self.settings.setValue("board/address", self.probe.address)
            status(self.connection_state, "●  摄像头已连接", "good")
            status(self.live_info, "连接成功，可以开始运行。", "good")
            self.log("摄像头及四档控制测试通过" if self.probe.level == 4 else "摄像头测试通过")
        else:
            status(self.connection_state, "●  暂时无法连接", "bad")
            status(self.live_info, message if message.startswith("视频已连通") else
                   "请核对 OLED 上的 IP，并确认电脑和设备在同一网络。", "bad")
            self.log(message)

    def probe_finished(self):
        self.probe.wait()
        self.probe.deleteLater()
        self.probe = None
        self.sync_actions()
        self.close_when_idle()

    def toggle_live(self):
        if self.job:
            self.job.requestInterruption()
            self.sync_actions()
            return
        if not self.flash.busy and self.probe is None and (address := self.validated_address()):
            self.start_live(address, self.level, reset_records=True)
        else:
            self.sync_actions()

    def start_live(self, address, level, reset_records=False):
        self.last_state = None
        self.last_event = None
        if reset_records:
            self.records.clear()
            self.empty_records.show()
        self.settings.setValue("board/level", level)
        if level == 4:
            self.reset_board_roster("正在同步板载名单")
        bind(self.identity, "等待画面")
        status(self.outcome, "")
        status(self.video_state, "正在启动…", "wait")
        status(self.connection_state, "●  正在连接摄像头…", "wait")
        status(self.live_info, "连接设备并加载识别模型。")
        self.video.show_frame(overlay="正在启动摄像头…")
        status(self.power_state, "正在启动", "wait")
        self.log(msg("启动{} · {}", self.mode.group.checkedButton().text(), address))
        self.start_job(address, level)

    def start_job(self, address, level, registration=None):
        self.job_error = ""
        self.job = VideoJob(address, level, self.store, self, registration)
        self.job.preview_ready.connect(self.consume_video)
        self.job.registry_changed.connect(self.show_board_roster)
        self.job.failed.connect(self.video_failed)
        self.job.finished.connect(self.video_finished)
        self.job.start()
        self.sync_actions()

    def consume_video(self):
        job = self.sender()
        if job is not None and job is self.job and (preview := job.take_preview()) is not None:
            self.show_video(*preview)

    def show_video(self, image, box, guide, stream, state, name, count, frame_rate=0):
        if self.closing or self.job is None or self.job.isInterruptionRequested():
            return
        issue = STREAM_STATES.get(stream, stream)
        current = bool(image is not None and not stream)
        if self.job.registration:
            guidance = issue or ENROLL_STATES.get(state, state)
            if not issue and state.startswith("HOLD STILL "):
                guidance = msg("请保持稳定 {}。", state.split()[-1])
            self.enroll_video.show_frame(image, guide=guide, overlay=issue)
            status(self.capture_info, guidance, "wait" if issue else "")
            self.capture_bar.setValue(count)
            bind(self.capture_count, msg("已采集 {} / {} 帧", count, enroll.SAMPLES))
        else:
            outcome, tone = OUTCOMES.get(state, ("等待分析", ""))
            self.video.show_frame(image, box, guide=guide,
                                  overlay=issue or (msg("{}", name) if box and name else ""), tone=tone)
            key = (stream, state, name, count, frame_rate)
            if key == self.last_state:
                return
            self.last_state = key
            waiting_for_control = self.job.mode == 4 and state in ("WAITING FOR LEVEL 4 BOARD", "SYNCING USERS")
            active = current and not waiting_for_control
            if self.job.mode == 4:
                if waiting_for_control:
                    status(self.board_people_status, outcome, "wait")
                elif self.board_rows is not None:
                    status(self.board_people_status, msg("已同步 {} 人", len(self.board_rows)), "good")
            status(self.power_state, "系统运行中" if active else outcome if current else "等待摄像头",
                   "active" if active else "wait")
            video_status = "正在运行" if active else "连接中"
            if active and self.job.mode == 4 and frame_rate:
                video_status = msg("正在运行 · {} 帧/秒", frame_rate)
            status(self.video_state, video_status, "good" if active else "wait")
            if guide:
                bind(self.identity, "板端登记")
                status(self.outcome, msg("已采集 {} / {} 帧", count, enroll.SAMPLES), "wait")
                status(self.live_info, issue or ENROLL_STATES.get(state, state))
            else:
                bind(self.identity, "等待画面" if issue else msg("{}", name) if name else outcome)
                status(self.outcome, outcome if name and not issue else issue, tone if not issue else "wait")
                status(self.live_info, msg("视频来源  ·  {}", self.job.address) if current else
                       msg("正在重连 {}。可在「设备连接」填入 OLED 上的 IP。", self.job.address))
            event = (state, name) if current and state in EVENT_STATES else None
            if event is not None and event != self.last_event:
                self.records.insertItem(0, f"{datetime.now():%H:%M:%S}   {name} · {tr(outcome)}" if name
                                        else f"{datetime.now():%H:%M:%S}   {tr(outcome)}")
                if self.records.count() > 30:
                    self.records.takeItem(30)
                self.empty_records.hide()
                self.log(f"{name} {tr(outcome)}".strip())
            # Awaiting board confirmation can interrupt a result while the same face stays in view.
            if not (current and self.job.mode == 4 and state == "RECOGNIZING"):
                self.last_event = event
        if current and self.settings.value("board/address", type=str) != self.job.address:
            self.settings.setValue("board/address", self.job.address)
        status(self.connection_state, "●  摄像头已连接" if current else "●  正在连接摄像头…",
               "good" if current else "wait")

    def video_failed(self, message):
        self.job_error = message
        self.log(message)
        if self.job.registration:
            status(self.capture_info, "采集失败。请检查摄像头连接后重试。", "bad")
            bind(self.capture_info, message, "setToolTip")
        else:
            status(self.live_info, "运行失败。打开「日志」查看原因后重试。", "bad")
            status(self.connection_state, "●  运行失败", "bad")

    def video_finished(self):
        self.job.wait()
        registration, saved_id, mode = self.job.registration, self.job.saved_id, self.job.mode
        self.job.deleteLater()
        self.job = None
        if self.closing:
            self.close_when_idle()
            return
        status(self.connection_state, "●  摄像头已释放" if not self.job_error else "●  运行失败",
               "" if not self.job_error else "bad")
        if registration is None:
            if mode == 4:
                self.reset_board_roster()
            self.video.show_frame()
            bind(self.identity, "已停止")
            status(self.outcome, "")
            status(self.video_state, "待机")
            if not self.job_error:
                status(self.live_info, "已停止四档运行。" if mode == 4 else "已停止运行，可以重新启动或登记人脸。")
            self.log("已释放视频连接")
            if self.pending_registration:
                self.start_registration()
                return
            resume, self.resume_live = self.resume_live, None
            if resume:
                self.start_live(*resume)
        else:
            self.enroll_video.show_frame()
            self.cancel_enroll.setEnabled(True)
            bind(self.cancel_enroll, "返回名单")
            self.enroll_fields.setEnabled(True)
            if saved_id is not None:
                self.people.setCurrentIndex(0)
                self.refresh_people(saved_id)
                status(self.people_info, "登记成功。", "good")
                self.log("人脸登记成功")
            elif not self.job_error:
                self.people.setCurrentIndex(0)
                self.refresh_people()
                status(self.people_info, "已取消登记。")
            resume, self.resume_live = self.resume_live, None
            if resume:
                self.start_live(*resume)
        self.sync_actions()

    def make_people(self):
        self.people = QStackedWidget()
        page = QWidget()
        self.people.addWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        title_row = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)
        heading.addWidget(label("人员管理", "title"))
        self.people_count = note("三档门禁人员")
        heading.addWidget(self.people_count)
        title_row.addLayout(heading, 1)
        self.enroll_button = button("登记人脸", self.open_registration, "primary")
        title_row.addWidget(self.enroll_button)
        self.more = button("更多", lambda: None)
        menu = QMenu(self.more)
        self.clear_action = menu.addAction("清空人脸库", self.clear_people)
        bind(self.clear_action, "清空人脸库")
        self.more.setMenu(menu)
        title_row.addWidget(self.more)
        layout.addLayout(title_row)
        roster, body = panel()
        layout.addWidget(roster, 1)
        self.table = QTableWidget(0, 3)
        self.translate_headers()
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(2, 198)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(62)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        body.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.people_info = note()
        row.addWidget(self.people_info, 1)
        self.delete_button = button("删除人员", self.delete_person, "danger")
        row.addWidget(self.delete_button)
        body.addLayout(row)
        self.make_registration()
        self.board_people = self.make_board_people()
        self.people.addWidget(self.board_people)
        self.refresh_people()
        if self.level == 4:
            self.people.setCurrentWidget(self.board_people)
        return self.people

    def make_board_people(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label("板载人员", "title"))
        group, body = panel()
        layout.addWidget(group, 1)
        body.addWidget(note("用 OLED 菜单登记、删除或修改通行权限。保存后名单会自动同步。"))
        self.board_people_status = note("开启四档实时运行后同步名单。")
        body.addWidget(self.board_people_status)
        self.board_table = QTableWidget(0, 2)
        self.board_table.verticalHeader().hide()
        self.board_table.verticalHeader().setDefaultSectionSize(48)
        self.board_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.board_table.setShowGrid(False)
        self.board_table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.board_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        bind(self.board_table, "板载人员", "setAccessibleName")
        self.translate_headers()
        body.addWidget(self.board_table, 1)
        body.addWidget(button("打开实时运行", lambda: self.show_page(0)), 0, Qt.AlignmentFlag.AlignRight)
        self.board_rows = None
        return page

    def reset_board_roster(self, message="开启四档实时运行后同步名单。"):
        self.board_rows = None
        self.board_table.setRowCount(0)
        status(self.board_people_status, message)

    def show_board_roster(self, rows):
        if self.job is None or self.job.mode != 4 or self.job.isInterruptionRequested():
            return
        self.board_rows = rows
        self.fill_board_roster()
        status(self.board_people_status, msg("已同步 {} 人", len(rows)), "good")
        self.log(msg("已同步板载名单 · {} 人", len(rows)))

    def fill_board_roster(self):
        rows = self.board_rows or ()
        self.board_table.setRowCount(len(rows))
        for row, (user_id, allowed) in enumerate(rows):
            self.board_table.setItem(row, 0, QTableWidgetItem(f"U{user_id:02d}"))
            self.board_table.setItem(row, 1, QTableWidgetItem(tr("允许通行" if allowed else "禁止通行")))

    def translate_headers(self):
        self.table.setHorizontalHeaderLabels([tr(key) for key in ("编号", "姓名", "通行权限")])
        if hasattr(self, "board_table"):
            self.board_table.setHorizontalHeaderLabels([tr(key) for key in ("编号", "通行权限")])
            if hasattr(self, "board_rows"):
                self.fill_board_roster()

    def refresh_people(self, highlight=None):
        try:
            self.users = sorted(self.store.users(), key=lambda user: user.user_id)
            status(self.people_info, "切换右侧开关可直接修改通行权限。" if self.users else "人脸库为空，可以登记第一位人员。")
            self.available_id = next((n for n in face_store.USER_IDS if n not in {u.user_id for u in self.users}), None)
        except (OSError, ValueError) as error:
            status(self.people_info, msg("无法读取人脸库。{}", str(error)), "bad")
            self.users, self.available_id = [], None
        self.table.clearContents()
        self.table.setRowCount(len(self.users))
        for row, user in enumerate(self.users):
            for column, value in enumerate((f"{user.user_id:02d}", user.name)):
                self.table.setItem(row, column, QTableWidgetItem(value))
            switch = Toggle("允许通行" if user.allowed else "禁止通行")
            bind(switch, msg("{}的通行权限", user.name), "setAccessibleName")
            switch.setChecked(user.allowed)
            switch.clicked.connect(lambda allowed, person=user, control=switch:
                                   self.change_permission(person, control, allowed))
            self.table.setCellWidget(row, 2, switch)
            if highlight == user.user_id:
                self.table.selectRow(row)
        bind(self.people_count, msg("已登记 {} / {} 人 · 三档门禁", len(self.users), len(face_store.USER_IDS)))
        self.clear_action.setEnabled(bool(self.users))
        self.selection_changed()
        if hasattr(self, "flash"):
            self.sync_actions()

    def selected_user(self):
        rows = self.table.selectionModel().selectedRows()
        return self.users[rows[0].row()] if rows and rows[0].row() < len(self.users) else None

    def selection_changed(self):
        user = self.selected_user()
        self.delete_button.setEnabled(user is not None)

    def apply_people_change(self, operation, message, user_id=None):
        try:
            operation()
        except (OSError, ValueError) as error:
            status(self.people_info, msg("操作失败。{}", str(error)), "bad")
            return
        self.refresh_people(user_id)
        status(self.people_info, message, "good")

    def change_permission(self, user, control, allowed):
        try:
            self.store.set_permission(user.user_id, allowed)
        except (OSError, ValueError) as error:
            control.setChecked(not allowed)
            status(self.people_info, msg("权限保存失败。{}", str(error)), "bad")
            return
        bind(control, "允许通行" if allowed else "禁止通行")
        status(self.people_info, msg("已更新「{}」的通行权限。", user.name), "good")

    def confirm_delete(self, text):
        dialog = QMessageBox(QMessageBox.Icon.Warning, tr("确认删除"), tr(text), parent=self)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        remove = dialog.addButton(tr("确认删除"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton(tr("取消"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is remove

    def delete_person(self):
        if (user := self.selected_user()) and self.confirm_delete(msg("删除「{}」的人脸和通行权限？", user.name)):
            self.apply_people_change(lambda: self.store.remove(user.user_id), "人员已删除。")

    def clear_people(self):
        if self.users and self.confirm_delete(msg("清空人脸库将删除本机登记的 {} 人。确定清空？", len(self.users))):
            self.apply_people_change(self.store.clear, "人脸库已清空。")

    def make_registration(self):
        page = QWidget()
        self.people.addWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label("登记人脸", "title"))
        columns = QHBoxLayout()
        columns.setSpacing(16)
        layout.addLayout(columns, 1)
        camera_panel, camera = panel()
        columns.addWidget(camera_panel, 7)
        self.enroll_video = VideoView("开始采集后显示取景框")
        camera.addWidget(self.enroll_video, 1)
        self.capture_info = note()
        camera.addWidget(self.capture_info)
        self.capture_count = label()
        camera.addWidget(self.capture_count)
        self.capture_bar = ProgressBar()
        self.capture_bar.setRange(0, enroll.SAMPLES)
        self.capture_bar.setTextVisible(False)
        camera.addWidget(self.capture_bar)
        info_panel, info = panel()
        info_panel.setMinimumWidth(285)
        columns.addWidget(info_panel, 3)
        info.addWidget(label("人员信息", "heading"))
        self.enroll_fields = QWidget()
        info.addWidget(self.enroll_fields)
        form = QFormLayout(self.enroll_fields)
        form.setContentsMargins(0, 0, 0, 0)
        self.enroll_id = label()
        form.addRow(label("编号"), self.enroll_id)
        self.enroll_name = LineEdit()
        bind(self.enroll_name, "输入显示姓名", "setPlaceholderText")
        form.addRow(label("姓名"), self.enroll_name)
        self.enroll_permission = Segments(("允许通行", "禁止通行"))
        form.addRow(label("权限"), self.enroll_permission)
        info.addStretch()
        self.capture_button = button("开始采集", self.capture_clicked, "primary")
        info.addWidget(self.capture_button)
        self.cancel_enroll = button("返回名单", self.exit_registration)
        info.addWidget(self.cancel_enroll)

    def open_registration(self):
        if self.level == 4 or self.available_id is None:
            return
        bind(self.enroll_id, str(self.available_id))
        self.enroll_name.clear()
        self.enroll_permission.select(0)
        self.enroll_fields.setEnabled(True)
        self.enroll_video.show_frame()
        bind(self.capture_count, msg("已采集 {} / {} 帧", 0, enroll.SAMPLES))
        self.capture_bar.setValue(0)
        status(self.capture_info, "请准备让一张完整人脸入镜。")
        bind(self.cancel_enroll, "返回名单")
        self.people.setCurrentIndex(1)
        self.enroll_name.setFocus()
        self.sync_actions()

    def capture_clicked(self):
        name = self.enroll_name.text().strip()
        if not name:
            status(self.capture_info, "请输入姓名。", "bad")
            self.enroll_name.setFocus()
            return
        if self.flash.busy or self.probe or self.pending_registration or (
            self.job and (self.job.registration is not None or self.job.isInterruptionRequested())
        ):
            return
        address = self.job.address if self.job else self.validated_address()
        if address is None:
            return
        user_id = int(self.enroll_id.text())
        try:
            if any(user.user_id == user_id for user in self.store.users()):
                status(self.capture_info, "此编号已被使用。返回名单后重新登记。", "bad")
                return
        except (OSError, ValueError) as error:
            status(self.capture_info, str(error), "bad")
            return
        self.pending_registration = address, (user_id, name, self.enroll_permission.group.checkedId() == 0)
        self.enroll_fields.setEnabled(False)
        bind(self.cancel_enroll, "取消登记")
        self.capture_bar.setValue(0)
        bind(self.capture_count, msg("已采集 {} / {} 帧", 0, enroll.SAMPLES))
        if self.job:
            self.resume_live = self.job.address, self.job.mode
            self.job.requestInterruption()
            status(self.capture_info, "正在暂停运行，等待摄像头释放…", "wait")
        else:
            self.start_registration()
        self.sync_actions()

    def start_registration(self):
        address, registration = self.pending_registration
        self.pending_registration = None
        status(self.capture_info, "正在连接摄像头…", "wait")
        self.start_job(address, 3, registration)

    def exit_registration(self):
        if self.pending_registration:
            self.pending_registration = None
        elif self.job and self.job.registration:
            self.job.requestInterruption()
            self.cancel_enroll.setEnabled(False)
            status(self.capture_info, "正在取消采集…", "wait")
            return
        self.people.setCurrentIndex(0)
        self.refresh_people()

    def flash_finished(self, level):
        self.mode.group.button(level - 2).setChecked(True)
        self.mode_changed()
        self.settings.setValue("board/level", level)
        if self.flash.wifi_mode.group.checkedId() == 2:
            self.address.setText(DEFAULT_IP)
        self.address_changed()

    def test_after_flash(self):
        self.show_page(0)
        self.device_button.setChecked(True)
        self.toggle_connection(True)
        self.test_connection()

    def close_when_idle(self):
        if self.closing and not self.job and not self.probe:
            QTimer.singleShot(0, self.close)

    def closeEvent(self, event):
        if self.flash.busy:
            status(self.connection_state, "●  请在烧录完成后关闭窗口", "wait")
            event.ignore()
        elif self.job or self.probe:
            self.closing = True
            self.pending_registration = self.resume_live = None
            if self.job:
                self.job.requestInterruption()
            status(self.connection_state, "●  正在释放摄像头…", "wait")
            self.centralWidget().setEnabled(False)
            event.ignore()
        else:
            event.accept()


def main():
    if sys.platform == "win32":
        # FreeType honors the console font's grayscale antialiasing preference.
        os.environ.setdefault("QT_QPA_PLATFORM", "windows:fontengine=freetype")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    load_console_fonts()
    settings = QSettings("AIE", "ESP32-CAM 门禁控制台")
    i18n.language = "en" if settings.value("ui/language") == "en" else "zh"
    lock = QSharedMemory("AIE.ESP32CAM.DoorConsole")
    if not lock.create(1):
        QMessageBox.information(None, tr("门禁控制台"), tr("控制台已在运行，请切回现有窗口。"))
        return 0
    window = Console(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        ctypes.windll.user32.MessageBoxW(None, f"控制台无法启动。\n{error}", "ESP32-CAM", 0x10)
        raise
