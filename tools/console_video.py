"""Run camera work outside the Qt event loop."""

from importlib import import_module
from time import monotonic
from threading import Event
from urllib.request import ProxyHandler, build_opener

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from shared.pc.live_camera import MAX_BOX_AGE_SEC, board_stream, jpeg_parts

LEVELS = {2: "level2-face-detection", 3: "level3-face-access"}
enroll = import_module(f"{LEVELS[3]}.enroll")
face_store = import_module(f"{LEVELS[3]}.face_store")

STREAM_STATES = {
    "WAITING FOR CAMERA": "等待摄像头画面",
    "VIDEO LOST - RETRYING": "视频连接中断 · 正在重连",
    "VIDEO PAUSED - WAITING": "画面超时 · 等待恢复",
}

ENROLL_STATES = {
    "CENTER YOUR FACE": "请将人脸移入取景框。",
    "ONE FACE AT A TIME": "请让画面中只留一张人脸。",
    "MOVE BACK": "请稍微后退。",
    "FIT WHOLE FACE IN THE BOX": "请将整张人脸放进取景框。",
    "MOVE CLOSER": "请稍微靠近摄像头。",
    "CAPTURING - HOLD STILL": "正在采集，请保持稳定。",
    "COMPLETE": "采集完成，正在保存。",
}


class VideoJob(QThread):
    preview = Signal(object, object, object, str, str, str, int)
    failed = Signal(str)

    def __init__(self, address, mode, store, parent=None, registration=None):
        super().__init__(parent)
        self.address, self.mode, self.store = address, mode, store
        self.registration = registration
        self.saved_id = None
        self.last_key = None
        self.image = None

    def publish(self, snapshot, state, analyzed=None, face=None, *, name="", guide=None, count=0):
        if self.isInterruptionRequested():
            return False
        frame = snapshot.fresh_frame
        box = None
        if (frame is not None and analyzed is not None and face is not None
                and frame.connection == analyzed.connection and monotonic() - analyzed.received_at < MAX_BOX_AGE_SEC):
            box = tuple(float(value) for value in face[:4])
        sequence = None if frame is None else frame.sequence
        key = sequence, box, snapshot.status, state, name, count
        if key != self.last_key:
            if self.last_key is None or sequence != self.last_key[0]:
                if frame is None:
                    self.image = None
                else:
                    data = frame.image
                    self.image = QImage(data.data, data.shape[1], data.shape[0], data.strides[0],
                                        QImage.Format.Format_BGR888).copy()
            self.last_key = key
            self.preview.emit(self.image, box, guide, snapshot.status, state, name, count)
        self.msleep(15)
        return not self.isInterruptionRequested()

    def run(self):
        try:
            host, stream = board_stream(self.address)
            if self.registration is not None:
                embedding = enroll.capture_embedding(stream, self.publish)
                if embedding is not None and not self.isInterruptionRequested():
                    user_id, name, allowed = self.registration
                    self.store.put(user_id, name, allowed, embedding)
                    self.saved_id = user_id
            elif self.mode == 2:
                import_module(f"{LEVELS[2]}.run").run(host, stream, self.publish)
            else:
                import_module(f"{LEVELS[3]}.run").run(host, stream, self.store, self.publish)
        except Exception as error:
            if not self.isInterruptionRequested():
                self.failed.emit(str(error))


class ConnectionProbe(QThread):
    result = Signal(bool, str)

    def __init__(self, address, parent=None):
        super().__init__(parent)
        self.address = address

    def run(self):
        try:
            _, url = board_stream(self.address)
            opener = build_opener(ProxyHandler({}))
            with opener.open(url, timeout=4) as response:
                frame = next(jpeg_parts(response, Event()), None)
                if frame is None or not frame.startswith(b"\xff\xd8"):
                    raise ValueError("设备未返回有效的摄像头画面。")
            self.result.emit(True, "")
        except (OSError, ValueError) as error:
            self.result.emit(False, str(error))
