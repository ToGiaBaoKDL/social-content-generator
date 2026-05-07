import glob
import os
import argparse
import subprocess
import yt_dlp
from pathlib import Path


def download_video(
    url: str,
    output_name: str,
    splits: int = 1,
    quality: str = "720p",
    no_audio: bool = False,
    overlap: float = 0.0,
):
    project_root = str(Path(__file__).resolve().parents[1])

    out_dir = os.path.join(project_root, "assets", "backgrounds", output_name)
    os.makedirs(out_dir, exist_ok=True)

    out_template = f"{out_dir}/{output_name}_original.%(ext)s"

    # Configure format based on quality and audio preferences
    qualities = {
        "1080p": "bestvideo[height<=1080][ext=mp4]",
        "720p": "bestvideo[height<=720][ext=mp4]",
        "480p": "bestvideo[height<=480][ext=mp4]",
        "best": "bestvideo[ext=mp4]",
    }

    video_format = qualities.get(quality, qualities["720p"])

    if no_audio:
        final_format = video_format
    else:
        final_format = f"{video_format}+bestaudio[ext=m4a]/best[ext=mp4]"

    ydl_opts = {
        "format": final_format,
        "outtmpl": out_template,
        "merge_output_format": "mp4",
        "quiet": False,
        "concurrent_fragment_downloads": 5,
        "retries": 3,
    }

    print(f"Downloading background from {url} to {out_dir}...")
    print(f"Quality: {quality} | Audio: {'No' if no_audio else 'Yes'}")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    downloaded_files = glob.glob(os.path.join(out_dir, f"{output_name}_original.*"))
    if not downloaded_files:
        print("Download failed or file not found.")
        return

    main_file = downloaded_files[0]
    for f in downloaded_files:
        if f.endswith(".mp4"):
            main_file = f
            break

    print(f"\n[+] Đã tải thành công file gốc: {main_file}")

    if splits > 1:
        print(
            f"\n[*] Đang tiến hành chia video ra làm {splits} phần bằng FFmpeg (tốc độ siêu tốc)..."
        )
        try:
            probe_cmd = [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                main_file,
            ]
            duration = float(subprocess.check_output(probe_cmd).decode().strip())

            if overlap < 0 or overlap >= 1:
                print("Overlap ratio phải nằm trong khoảng [0, 1). Mặc định về 0.")
                overlap = 0.0

            part_duration = duration / (1 + (1 - overlap) * (splits - 1))

            existing_parts = glob.glob(
                os.path.join(out_dir, f"{output_name}_part*.mp4")
            )
            start_num = 1
            if existing_parts:
                indices = []
                for p in existing_parts:
                    base = str(p).replace("\\", "/").split("/")[-1]
                    name_stripped = base.replace(f"{output_name}_part", "").replace(
                        ".mp4", ""
                    )
                    if name_stripped.isdigit():
                        indices.append(int(name_stripped))
                if indices:
                    start_num = max(indices) + 1

            for i in range(splits):
                start_time = i * part_duration * (1 - overlap)
                part_num = start_num + i
                out_part_file = f"{out_dir}/{output_name}_part{part_num:02d}.mp4"
                print(
                    f"  -> Exporting part {part_num} (current chunk {i + 1}/{splits}): {out_part_file} (từ {start_time:.1f}s đến {start_time + part_duration:.1f}s)"
                )

                cmd = [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    str(start_time),
                    "-i",
                    main_file,
                    "-t",
                    str(part_duration),
                    "-c",
                    "copy",
                    out_part_file,
                ]
                subprocess.run(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )

            print("\n[+] Hoàn tất chia video!")

            print(f"[*] Removing original heavy file: {main_file}")
            os.remove(main_file)
            print("[+] Original file deleted.")

        except Exception as e:
            print(f"Lỗi trong quá trình cắt video: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Download background videos from YouTube, optionally split them, and auto-delete the original."
    )
    parser.add_argument("url", help="URL of the YouTube video")
    parser.add_argument(
        "--name",
        "-n",
        default="minecraft",
        help="Output name and folder name (default: minecraft)",
    )
    parser.add_argument(
        "--splits",
        "-s",
        type=int,
        default=1,
        help="Number of equal parts to split the video into (default: 1)",
    )
    parser.add_argument(
        "--quality",
        "-q",
        choices=["1080p", "720p", "480p", "best"],
        default="720p",
        help="Video resolution quality (default: 720p). Lower quality is faster and uses less storage.",
    )
    parser.add_argument(
        "--no-audio",
        action="store_true",
        help="Download video WITHOUT audio to save disk space and improve speed.",
    )

    parser.add_argument(
        "--overlap",
        "-o",
        type=float,
        default=0.0,
        help="Overlap ratio between parts (0.0 to 0.99). Helps generate more parts from a single video (default: 0.0)",
    )

    args = parser.parse_args()
    download_video(
        args.url, args.name, args.splits, args.quality, args.no_audio, args.overlap
    )
