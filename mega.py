"""Download public MEGA file links.

A MEGA link carries the file's key after the '#': https://mega.nz/file/<id>#<key>
(or the older https://mega.nz/#!<id>!<key>). MEGA's API hands out a temporary
download address for the id, the file comes down encrypted, and the key
decrypts it with AES-128 in CTR mode -- the same thing MEGA's own web page,
rclone and megatools do. Folder links aren't supported; they open in a browser.
"""

import base64
import json
import re
import struct
from typing import Callable, Optional, Tuple

import net

API = "https://g.api.mega.co.nz/cs"

_FILE_LINK = re.compile(r"mega(?:\.co)?\.nz/(?:file/([\w-]{8})#([\w-]{43})|#!([\w-]{8})!([\w-]{43}))")

try:
    import requests
except Exception:
    requests = None


class MegaError(Exception):
    pass


# MEGA's API error codes that a user can do something about.
_ERRORS = {-2: "MEGA rejected the request", -9: "the file was removed from MEGA", -11: "access denied by MEGA",
           -16: "the file's account was suspended", -17: "MEGA's download quota is used up for now, try again later",
           -18: "MEGA is temporarily unavailable, try again later"}


def parse_link(url: str) -> Optional[Tuple[str, str]]:
    """(file id, key) for a MEGA file link, or None."""
    m = _FILE_LINK.search(url or "")
    if not m:
        return None
    return (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))


def is_file_link(url: str) -> bool:
    return parse_link(url) is not None


def _b64(s: str) -> bytes:
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4))


def _keys(key_b64: str) -> Tuple[bytes, int]:
    """AES key and the CTR starting counter from a link's 256-bit key."""
    a = struct.unpack(">8I", _b64(key_b64))
    key = struct.pack(">4I", a[0] ^ a[4], a[1] ^ a[5], a[2] ^ a[6], a[3] ^ a[7])
    counter = (a[4] << 96) | (a[5] << 64)
    return key, counter


def _name(attr_b64: str, key: bytes) -> str:
    from Cryptodome.Cipher import AES
    data = _b64(attr_b64)
    data += b"\0" * (-len(data) % 16)
    plain = AES.new(key, AES.MODE_CBC, iv=b"\0" * 16).decrypt(data).rstrip(b"\0")
    if plain.startswith(b"MEGA"):
        try:
            return json.loads(plain[4:].decode("utf-8", "replace")).get("n", "")
        except ValueError:
            pass
    return ""


def file_info(url: str, user_agent: str, http_post: Optional[Callable] = None) -> dict:
    """{'name', 'size', 'url'} for a MEGA file link. Raises MegaError."""
    parsed = parse_link(url)
    if not parsed:
        raise MegaError("not a MEGA file link")
    fid, key_b64 = parsed
    payload = [{"a": "g", "g": 1, "ssl": 2, "p": fid}]
    if http_post is None:
        if requests is None:
            raise MegaError("requests isn't installed")
        r = requests.post(API, params={"id": 1}, json=payload, timeout=30, headers={"User-Agent": user_agent})
        r.raise_for_status()
        reply = r.json()
    else:
        reply = http_post(payload)
    if isinstance(reply, int):
        raise MegaError(_ERRORS.get(reply, f"MEGA error {reply}"))
    item = reply[0] if isinstance(reply, list) and reply else {}
    if isinstance(item, int):
        raise MegaError(_ERRORS.get(item, f"MEGA error {item}"))
    if "g" not in item:
        raise MegaError("MEGA didn't return a download address")
    key, _ = _keys(key_b64)
    return {"name": _name(item.get("at", ""), key), "size": int(item.get("s", 0)), "url": item["g"]}


def decryptor(key_b64: str):
    """A function that decrypts the file's bytes in order, chunk by chunk."""
    from Cryptodome.Cipher import AES
    from Cryptodome.Util import Counter
    key, counter = _keys(key_b64)
    cipher = AES.new(key, AES.MODE_CTR, counter=Counter.new(128, initial_value=counter))
    return cipher.decrypt


def download(url: str, dest: str, user_agent: str, progress: Callable[[int, int], None] = lambda g, t: None) -> str:
    """Download and decrypt a MEGA file link to `dest`. Returns the file's name."""
    info = file_info(url, user_agent)
    _fid, key_b64 = parse_link(url)
    decrypt = decryptor(key_b64)
    r = net.get(info["url"], stream=True, timeout=60, headers={"User-Agent": user_agent})
    if r.status_code == 509:
        raise MegaError(_ERRORS[-17])
    r.raise_for_status()
    got = 0
    with open(dest, "wb") as f:
        for chunk in r.iter_content(chunk_size=1024 * 256):
            if chunk:
                f.write(decrypt(chunk))
                got += len(chunk)
                progress(got, info["size"])
    if info["size"] and got != info["size"]:
        raise MegaError(f"the download stopped early ({got} of {info['size']} bytes)")
    return info["name"]
