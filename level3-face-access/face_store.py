"""Local JSON user registry and cosine matching for Level 3."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import Enum
import json
import os
from pathlib import Path
import tempfile

import numpy as np

from shared.pc.face_models import EMBEDDING_SIZE, normalize_embedding

DATA_PATH = Path(__file__).with_name("data") / "faces.json"
MATCH_THRESHOLD = 0.25
USER_IDS = range(8)


class AccessOutcome(Enum):
    AUTHORIZED = "AUTHORIZED"
    DENIED = "REGISTERED / NO ACCESS"
    UNKNOWN = "UNREGISTERED"


@dataclass(frozen=True)
class User:
    user_id: int
    name: str
    allowed: bool
    embedding: np.ndarray


@dataclass(frozen=True)
class AccessResult:
    outcome: AccessOutcome
    name: str
    similarity: float


class FaceStore:
    def __init__(self, path=DATA_PATH):
        self.path = Path(path)

    def users(self):
        try:
            entries = json.loads(self.path.read_text(encoding="utf-8"))["users"]
        except FileNotFoundError:
            return []
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid face store at {self.path}") from error

        try:
            users = []
            if not isinstance(entries, list):
                raise ValueError("Expected a list of users")
            for entry in entries:
                user_id, name, permission = entry["id"], entry["name"], entry["permission"]
                embedding = np.asarray(entry["feat"], dtype=np.float32)
                if (
                    type(user_id) is not int or user_id not in USER_IDS
                    or not isinstance(name, str) or type(permission) is not int
                    or permission not in (0, 1) or embedding.shape != (EMBEDDING_SIZE,)
                    or not np.isfinite(embedding).all()
                ):
                    raise ValueError("Invalid user record")
                users.append(User(user_id, name, bool(permission), embedding))
            if len({user.user_id for user in users}) != len(users):
                raise ValueError("Duplicate user IDs")
            return users
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"Invalid face store at {self.path}: {error}") from error

    def put(self, user_id, name, allowed, embedding):
        if user_id not in USER_IDS or not name.strip():
            raise ValueError("Select a user ID from 0 to 7 and enter a name")
        entry = User(user_id, name.strip(), allowed, normalize_embedding(embedding))
        with self._edit() as users:
            users[user_id] = entry

    def remove(self, user_id):
        with self._edit() as users:
            if user_id not in users:
                raise ValueError(f"User {user_id} does not exist")
            del users[user_id]

    def set_permission(self, user_id, allowed):
        with self._edit() as users:
            if user_id not in users:
                raise ValueError(f"User {user_id} does not exist")
            users[user_id] = replace(users[user_id], allowed=allowed)

    def clear(self):
        with self._edit() as users:
            users.clear()

    def match(self, embedding):
        best_user = None
        best_similarity = -1.0
        for user in self.users():
            similarity = float(np.dot(embedding, user.embedding))
            if similarity > best_similarity:
                best_user, best_similarity = user, similarity
        if best_user is None or best_similarity < MATCH_THRESHOLD:
            return AccessResult(
                AccessOutcome.UNKNOWN, "", 0.0 if best_user is None else best_similarity
            )
        outcome = AccessOutcome.AUTHORIZED if best_user.allowed else AccessOutcome.DENIED
        return AccessResult(outcome, best_user.name, best_similarity)

    @contextmanager
    def _edit(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix(".lock").open("a+b") as lock:
            if os.name == "nt":
                from msvcrt import LK_LOCK, locking
                lock.seek(0)
                locking(lock.fileno(), LK_LOCK, 1)
            else:
                from fcntl import LOCK_EX, flock
                flock(lock, LOCK_EX)

            users = {user.user_id: user for user in self.users()}
            yield users
            entries = [
                {
                    "id": user.user_id, "name": user.name,
                    "permission": int(user.allowed), "feat": user.embedding.tolist(),
                }
                for _, user in sorted(users.items())
            ]
            # Replace only after writing a complete, flushed JSON file.
            temp_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=self.path.parent, delete=False,
                ) as temporary:
                    temp_path = Path(temporary.name)
                    json.dump({"users": entries}, temporary, ensure_ascii=False)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                os.replace(temp_path, self.path)
            finally:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
