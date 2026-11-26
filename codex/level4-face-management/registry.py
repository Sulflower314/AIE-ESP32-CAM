"""Cache the current board registry in memory for PC-side face matching."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException
from struct import Struct
from urllib.parse import urljoin
from urllib.request import ProxyHandler, build_opener

import numpy as np

from shared.pc.face_models import EMBEDDING_SIZE, best_face_index, normalize_embedding

HEADER = Struct("!4sIB")
USER_LIMIT = 8
RECORD_SIZE = 2 + 4 * EMBEDDING_SIZE
MAX_BYTES = HEADER.size + USER_LIMIT * RECORD_SIZE


@dataclass(frozen=True)
class BoardUser:
    allowed: bool
    feature: np.ndarray


def decode_snapshot(payload):
    if len(payload) < HEADER.size:
        raise ValueError("Truncated user snapshot")
    tag, revision, count = HEADER.unpack_from(payload)
    if tag != b"L4B2" or count > USER_LIMIT or len(payload) != HEADER.size + count * RECORD_SIZE:
        raise ValueError("Invalid user snapshot")
    users = {}
    for offset in range(HEADER.size, len(payload), RECORD_SIZE):
        user_id, allowed = payload[offset:offset + 2]
        if not 1 <= user_id <= USER_LIMIT or user_id in users or allowed > 1:
            raise ValueError("Invalid user record")
        feature = np.frombuffer(payload, dtype="<f4", count=EMBEDDING_SIZE, offset=offset + 2)
        users[user_id] = BoardUser(bool(allowed), normalize_embedding(feature))
    return revision, users


def fetch_snapshot(url):
    opener = build_opener(ProxyHandler({}))
    with opener.open(url, timeout=2.0) as response:
        return decode_snapshot(response.read(MAX_BYTES + 1))


def match_user(embedding, users):
    ids = sorted(users)
    index, _ = best_face_index(embedding, (users[user_id].feature for user_id in ids))
    return 0 if index is None else ids[index]


class RegistrySync:
    def __init__(self, stream_url, on_sync=None):
        self.url = urljoin(stream_url, "/level4/users")
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="level4-users")
        self.pending = None
        self.revision = None
        self.users = {}
        self.retry_at = 0.0
        self.last_error = None
        self.on_sync = on_sync

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.executor.shutdown(cancel_futures=True)

    def poll(self, revision, now):
        if self.pending is not None and self.pending.done():
            try:
                received, users = self.pending.result()
                if received == revision:
                    self.revision, self.users = received, users
                    self.last_error = None
                    if self.on_sync is None:
                        print(f"Synced {len(users)} users from the board.", flush=True)
                    else:
                        self.on_sync(tuple((user_id, user.allowed) for user_id, user in sorted(users.items())))
            except (OSError, ValueError, HTTPException) as error:
                if str(error) != self.last_error:
                    self.last_error = str(error)
                    print(f"User sync: {self.last_error}", flush=True)
            finally:
                self.pending = None

        if revision is None:
            return None
        if revision == self.revision:
            return self.users
        if self.pending is None and now >= self.retry_at:
            self.pending = self.executor.submit(fetch_snapshot, self.url)
            self.retry_at = now + 0.6
        return None
