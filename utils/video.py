import glob
import os
import random
import subprocess
import cv2
from pathlib import Path
from typing import Dict, Any, List, Tuple
from utils.console import ConsoleFormatter


def get_lineage(key: str) -> List[str]:
    if key == "main":
        return ["main"]
    if "_sub_" in key:
        parent = key.split("_sub_")[0]
        return ["main", parent, key]
    return ["main", key]


def _get_audio_duration(path: str) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    return float(subprocess.check_output(cmd).decode().strip())


def _resolve_bg_path(bg_path: str) -> str:
    if os.path.isabs(bg_path):
        return bg_path
    project_root = Path(__file__).resolve().parents[1]
    return str(project_root / bg_path)


def _pick_background(bg_path: str) -> str:
    if os.path.isdir(bg_path):
        vids = glob.glob(os.path.join(bg_path, "*.mp4"))
        if not vids:
            raise FileNotFoundError(f"No .mp4 background videos found in: {bg_path}")
        chosen = random.choice(vids)
        ConsoleFormatter.print_colored(
            f"  [video] Background: {os.path.basename(chosen)}", "CYAN"
        )
        return chosen
    if not os.path.exists(bg_path):
        raise FileNotFoundError(f"Background video not found: {bg_path}")
    return bg_path


def _has_audio_stream(path: str) -> bool:
    try:
        out = (
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a",
                    "-show_entries",
                    "stream=codec_name",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ]
            )
            .decode()
            .strip()
        )
        return len(out) > 0
    except Exception:
        return False


def build_timeline(
    manifest: Dict[str, Any],
    out_dir: str,
    video_width: int,
    video_height: int,
    margin_time: float = 0.0,
    gap: int = 40,
) -> Tuple[List[Dict], float]:
    clips_data = []
    current_time = 0.0
    target_w = video_width * 0.9
    max_allowed_h = video_height * 0.85
    for key, data in manifest.items():
        if "audio" not in data or "image" not in data:
            continue
        audio_path = os.path.join(out_dir, data["audio"])
        if not os.path.exists(audio_path):
            continue
        try:
            duration = _get_audio_duration(audio_path)
        except Exception:
            continue
        lineage_imgs = []
        for lk in get_lineage(key):
            if lk in manifest and "image" in manifest[lk]:
                img_path = os.path.join(out_dir, manifest[lk]["image"])
                if os.path.exists(img_path):
                    img = cv2.imread(img_path)
                    if img is not None:
                        lineage_imgs.append(
                            {
                                "path": img_path,
                                "h": img.shape[0],
                                "w": img.shape[1],
                            }
                        )
        if not lineage_imgs:
            continue
        current_gap = gap
        scaled_imgs = []
        for img_obj in lineage_imgs:
            scale = target_w / img_obj["w"]
            scaled_imgs.append(
                {
                    "path": img_obj["path"],
                    "scaled_w": target_w,
                    "scaled_h": img_obj["h"] * scale,
                }
            )
        total_h = sum(c["scaled_h"] for c in scaled_imgs) + current_gap * max(
            0, len(scaled_imgs) - 1
        )
        if total_h > max_allowed_h:
            sf = max_allowed_h / total_h
            for img in scaled_imgs:
                img["scaled_w"] *= sf
                img["scaled_h"] *= sf
            current_gap = int(current_gap * sf)
            total_h = sum(c["scaled_h"] for c in scaled_imgs) + current_gap * max(
                0, len(scaled_imgs) - 1
            )
        current_y = (video_height - total_h) / 2
        for img in scaled_imgs:
            img["y"] = int(current_y)
            img["x"] = int((video_width - img["scaled_w"]) / 2)
            current_y += img["scaled_h"] + current_gap
        clips_data.append(
            {
                "audio": audio_path,
                "images": scaled_imgs,
                "start": current_time,
                "duration": duration,
                "end": current_time + duration + margin_time,
            }
        )
        current_time += duration + margin_time
    return clips_data, current_time


def generate_video_ffmpeg(
    manifest: Dict[str, Any],
    out_dir: str,
    bg_path_raw: str,
    video_width: int,
    video_height: int,
    bg_volume: float = 0.1,
    margin_time: float = 0.0,
) -> str:
    bg_path = _pick_background(_resolve_bg_path(bg_path_raw))
    out_file = os.path.join(out_dir, "final_video.mp4")
    ConsoleFormatter.print_colored(
        f"\n[video] Generating vertical video → {out_file}", "CYAN", bold=True
    )
    clips_data, total_duration = build_timeline(
        manifest, out_dir, video_width, video_height, margin_time
    )
    if not clips_data:
        ConsoleFormatter.print_colored("  [video] No audio/images to render.", "YELLOW")
        return ""
    has_bg_audio = _has_audio_stream(bg_path)
    inputs = ["-stream_loop", "-1", "-i", bg_path]
    input_idx = 1
    fc: List[str] = []
    fc.append(
        f"[0:v]scale={video_width}:{video_height}:force_original_aspect_ratio=increase,"
        f"crop={video_width}:{video_height}:(in_w-{video_width})/2:(in_h-{video_height})/2,"
        f"trim=duration={total_duration},setpts=PTS-STARTPTS[bg_vid];"
    )
    if has_bg_audio:
        fc.append(f"[0:a]volume={bg_volume}[bg_a];")
    voice_inputs: List[str] = []
    for i, clip in enumerate(clips_data):
        inputs.extend(["-i", clip["audio"]])
        if margin_time > 0:
            fc.append(f"[{input_idx}:a]apad=pad_dur={margin_time}[v_a_{i}];")
            voice_inputs.append(f"[v_a_{i}]")
        else:
            voice_inputs.append(f"[{input_idx}:a]")
        input_idx += 1
    img_idx_map: Dict[str, int] = {}
    for clip in clips_data:
        for img in clip["images"]:
            path = img["path"]
            if path not in img_idx_map:
                inputs.extend(["-i", path])
                img_idx_map[path] = input_idx
                input_idx += 1
    if voice_inputs:
        concat = "".join(voice_inputs) + f"concat=n={len(voice_inputs)}:v=0:a=1"
        if has_bg_audio:
            fc.append(concat + "[voice_out];")
            fc.append("[bg_a][voice_out]amix=inputs=2:duration=longest[a_out];")
        else:
            fc.append(concat + "[a_out];")
    last_vid = "bg_vid"
    for oi, clip in enumerate(clips_data):
        for ii, img in enumerate(clip["images"]):
            sw, sh = int(img["scaled_w"]), int(img["scaled_h"])
            x, y = int(img["x"]), int(img["y"])
            idx = img_idx_map[img["path"]]
            tag = f"img_sc_{oi}_{ii}"
            vtag = f"v_{oi}_{ii}"
            fc.append(f"[{idx}:v]scale={sw}:{sh}[{tag}];")
            fc.append(
                f"[{last_vid}][{tag}]overlay={x}:{y}:"
                f"enable='between(t,{clip['start']},{clip['end']})'[{vtag}];"
            )
            last_vid = vtag
    filter_str = "".join(fc).rstrip(";")
    cmd = (
        ["ffmpeg", "-y", "-v", "warning"]
        + inputs
        + [
            "-filter_complex",
            filter_str,
            "-map",
            f"[{last_vid}]",
        ]
    )
    if voice_inputs or has_bg_audio:
        cmd += ["-map", "[a_out]" if voice_inputs else "[bg_a]"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "28",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-t",
        str(total_duration),
        out_file,
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        ConsoleFormatter.print_colored(
            f"\n[+] Video saved: {out_file}", "GREEN", bold=True
        )
        return out_file
    except subprocess.CalledProcessError as e:
        ConsoleFormatter.print_colored(
            f"  [video] FFmpeg failed (exit {e.returncode})", "RED"
        )
        ConsoleFormatter.print_colored(f"  STDERR:\n{e.stderr}", "RED")
        return ""
