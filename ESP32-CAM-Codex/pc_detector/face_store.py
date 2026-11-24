"""Local face feature store and matcher (level 3, PC-side comparison).

The board no longer stores or compares features. All identity data lives in
faces.json next to this script (git-ignored). The PC detects a face, extracts
a normalised 128-dim SFace feature, compares it here, and sends only the
decision code (A / D / U) to the board.

JSON layout:
{
  "users": [
    {"id": 0, "name": "Alice", "permission": 1, "feat": [0.012, ...]},
    ...
  ]
}
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STORE_PATH = os.path.join(HERE, "faces.json")

# SFace cosine similarity threshold. Official SFace suggests ~0.363 for
# cosine on good images; our GC2145 stream is noisy, so use a slightly
# lower value and rely on multi-frame stability + "deny by default".
MATCH_THRESHOLD = 0.25


def load():
    """Return list of users, or [] if no store exists yet."""
    if not os.path.exists(STORE_PATH):
        return []
    try:
        with open(STORE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("users", [])
    except Exception as e:
        print(f"WARN: cannot read {STORE_PATH}: {e}", flush=True)
        return []


def save(users):
    with open(STORE_PATH, "w", encoding="utf-8") as f:
        json.dump({"users": users}, f, ensure_ascii=False)


def put(user_id, name, permission, feat_vec):
    """Add or replace a user. feat_vec is a normalised numpy array (128,)."""
    users = load()
    entry = {
        "id": int(user_id),
        "name": name,
        "permission": int(permission),
        "feat": [float(x) for x in feat_vec],
    }
    users = [u for u in users if u.get("id") != int(user_id)]
    users.append(entry)
    users.sort(key=lambda u: u["id"])
    save(users)
    return users


def remove(user_id):
    users = [u for u in load() if u.get("id") != int(user_id)]
    save(users)
    return users


def clear():
    save([])


def match(feat_vec):
    """Compare a normalised feature against the store.

    Returns (result_code, name, similarity):
      b"A" authorised, b"D" registered-but-denied, b"U" unknown.
    """
    users = load()
    if not users:
        return b"U", "", 0.0

    best_sim = -1.0
    best_user = None
    for u in users:
        stored = np.asarray(u.get("feat", []), dtype=np.float32)
        if stored.size != feat_vec.size:
            continue
        sim = float(np.dot(feat_vec, stored))   # both L2-normalised -> cosine
        if sim > best_sim:
            best_sim = sim
            best_user = u

    if best_user is None or best_sim < MATCH_THRESHOLD:
        return b"U", "", best_sim
    code = b"A" if best_user.get("permission") == 1 else b"D"
    return code, best_user.get("name", ""), best_sim
