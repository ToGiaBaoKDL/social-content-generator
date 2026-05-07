import os
import json
from typing import Dict, Any, Optional

from utils.screenshot_base import sanitize


def post_id_from_url(url: str) -> str:
    return url.rstrip("/").split("/")[-1]


def artifact_dir(base_dir: str, account: str, url: str, settings_output) -> str:
    post_id = post_id_from_url(url)
    folder = f"{sanitize(account)}_{post_id}"
    root = settings_output.artifacts_dir
    return os.path.join(base_dir, root, folder)


def save_post(data: Dict[str, Any], out_dir: str, settings_output) -> str:
    data_filename = settings_output.data_filename
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, data_filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    return path


def load_post(out_dir: str, settings_output) -> Optional[Dict[str, Any]]:
    data_filename = settings_output.data_filename
    path = os.path.join(out_dir, data_filename)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
