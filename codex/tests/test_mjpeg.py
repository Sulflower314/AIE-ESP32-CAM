from http.client import HTTPResponse
from io import BufferedReader, BytesIO
from threading import Event
import unittest
from unittest.mock import Mock

from shared.pc.live_camera import MAX_JPEG_BYTES, jpeg_parts


def stream(*chunks):
    wire = bytearray(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
                     b"Content-Type: multipart/x-mixed-replace; boundary=frame\r\n\r\n")
    for chunk in chunks:
        wire.extend(b"%x\r\n" % len(chunk) + chunk + b"\r\n")
    wire.extend(b"0\r\n\r\n")
    response = HTTPResponse(Mock(makefile=Mock(return_value=BufferedReader(BytesIO(wire)))))
    response.begin()
    return jpeg_parts(response, Event())


class JpegPartsTests(unittest.TestCase):
    def test_board_headers_and_fragmented_custom_headers(self):
        parts = stream(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: 3\r\n\r\n", b"abc",
                       b"\r\n--frame\r\nContent-T", b"ype: image/jpeg\r\ncontent-length: 2\r\nX-Source: cam\r\n\r\n",
                       b"de\r\n--frame--\r\n")
        self.assertEqual(list(parts), [b"abc", b"de"])

    def test_invalid_size_and_truncated_body(self):
        header = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
        for invalid in (0, MAX_JPEG_BYTES + 1):
            with self.subTest(length=invalid), self.assertRaises(ValueError):
                list(stream(header % invalid))
        with self.assertRaises(OSError):
            list(stream(header % 4, b"abc"))
