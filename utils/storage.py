import os
import json
import re
import fsspec
from typing import Dict, Any, Optional
def _sanitize(s: str, max_len: int = 40) -> str:
    return re.sub(r"[^\w\-]", "_", s)[:max_len]
def post_id_from_url(url: str) -> str:
    return url.rstrip("/").split("/")[-1]
def artifact_dir(base_dir: str, account: str, url: str, settings_output) -> str:
    post_id = post_id_from_url(url)
    folder = f"{_sanitize(account)}_{post_id}"
    root = settings_output.artifacts_dir
    if "://" in root:
        return f"{root}/{folder}"
    return os.path.join(base_dir, root, folder)
def save_post(data: Dict[str, Any], out_dir: str, settings_output) -> str:
    data_filename = settings_output.data_filename
    path = (
        f"{out_dir}/{data_filename}"
        if "://" in out_dir
        else os.path.join(out_dir, data_filename)
    )
    fs, fs_path = fsspec.core.url_to_fs(out_dir)
    fs.makedirs(fs_path, exist_ok=True)
    with fsspec.open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    return path
def load_post(out_dir: str, settings_output) -> Optional[Dict[str, Any]]:
    data_filename = settings_output.data_filename
    path = (
        f"{out_dir}/{data_filename}"
        if "://" in out_dir
        else os.path.join(out_dir, data_filename)
    )
    fs, fs_path = fsspec.core.url_to_fs(path)
    if not fs.exists(fs_path):
        return None
    with fsspec.open(path, "r", encoding="utf-8") as f:
        return json.load(f)
