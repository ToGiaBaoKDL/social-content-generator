import os
import json
from typing import Dict, Any, List, Optional
from pathlib import Path
MANIFEST_FILENAME = "manifest.json"
def build_manifest(
    thread_post: Dict[str, Any],
    filtered_replies: List[Dict],
    screenshot_paths: Dict[str, str],
    out_dir: str,
) -> Dict[str, Any]:
    def _entry(key: str, post: Dict) -> Optional[Dict]:
        if key not in screenshot_paths:
            return None
        return {
            "image": os.path.basename(screenshot_paths[key]),
            "account": post.get("account", post.get("author", "")),
            "text": post.get("text", ""),
            "audio": None,
        }
    manifest: Dict[str, Any] = {}
    entry = _entry("main", thread_post)
    if entry:
        manifest["main"] = entry
    for idx, reply in enumerate(filtered_replies):
        reply_key = f"reply_{idx}"
        entry = _entry(reply_key, reply)
        if entry:
            manifest[reply_key] = entry
        for jdx, sub in enumerate(reply.get("replies", [])):
            sub_key = f"{reply_key}_sub_{jdx}"
            entry = _entry(sub_key, sub)
            if entry:
                manifest[sub_key] = entry
    save_manifest(manifest, out_dir)
    return manifest
def save_manifest(manifest: Dict[str, Any], out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, MANIFEST_FILENAME)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return path
def load_manifest(out_dir: str) -> Optional[Dict[str, Any]]:
    path = os.path.join(out_dir, MANIFEST_FILENAME)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
