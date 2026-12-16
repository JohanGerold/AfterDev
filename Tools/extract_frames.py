"""Extract scroll-scrubbed WebP frames from a Meshy AI / Google Flow MP4 video.

Usage:
    python Tools/extract_frames.py path/to/video.mp4 [--frames 96] [--width 1280] [--quality 82]

Outputs:
    Project/viewer/design/frames/frame_0001.webp ... frame_0096.webp
    Project/viewer/design/frames/manifest.json

The 3D startup site (Project/viewer/design/index.html) automatically detects
frames/manifest.json and upgrades the hero cinema canvas from the real-time
procedural 3D WebGL/Canvas twin-vault fallback to your smooth scroll-scrubbed
Meshy AI / Google Flow video sequence with zero code changes.
"""
from pathlib import Path
import argparse, json, shutil, subprocess, sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract smooth scroll-animation WebP frames from MP4/WebM.")
    parser.add_argument("video", type=Path, help="Input video file (e.g., from Google Flow / Meshy AI)")
    parser.add_argument("--frames", type=int, default=96, help="Target frame count (recommended 72–120 for 60fps)")
    parser.add_argument("--width", type=int, default=1280, help="Output width in pixels (keeps file size fast)")
    parser.add_argument("--quality", type=int, default=82, help="WebP quality (0–100)")
    parser.add_argument("--out", type=Path, default=None, help="Output frames directory (defaults to Project/viewer/design/frames; also supports Project/viewer/codex-design/frames)")
    args = parser.parse_args()

    if not args.video.is_file():
        sys.exit(f"Input video not found: {args.video}")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        sys.exit("ffmpeg and ffprobe are required on PATH. Install via `winget install Gyan.FFmpeg`.")

    root = Path(__file__).resolve().parents[1]
    out_dir = args.out.resolve() if args.out else (root / "Project" / "viewer" / "design" / "frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("frame_*.webp"):
        old.unlink()

    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(args.video)],
        capture_output=True, text=True, check=True,
    )
    duration = float(probe.stdout.strip())
    if duration <= 0:
        sys.exit("Could not determine positive video duration.")

    fps = max(1.0, args.frames / duration)
    vf = f"fps={fps:.4f},scale={args.width}:-2:flags=lanczos"
    pattern = str(out_dir / "frame_%04d.webp")

    subprocess.run(
        [ffmpeg, "-y", "-i", str(args.video), "-vf", vf, "-c:v", "libwebp", "-quality", str(args.quality), "-frames:v", str(args.frames), pattern],
        check=True,
    )

    frames = sorted(p.name for p in out_dir.glob("frame_*.webp"))
    manifest = {
        "source": args.video.name,
        "count": len(frames),
        "width": args.width,
        "pattern": "frames/frame_{index}.webp",
        "files": frames,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    total_kb = sum((out_dir / f).stat().st_size for f in frames) / 1024
    print(f"Extracted {len(frames)} WebP frames ({total_kb:.1f} KB total) into {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
