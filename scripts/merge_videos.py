import os
import glob
import math
import subprocess

INPUT_DIR = "all_videos"
OUTPUT_FILE = "combined_grid_recording.mp4"
TILE_W = 480
TILE_H = 270
SPEED = 3  # 3x fast


def main():
    videos = sorted(glob.glob(os.path.join(INPUT_DIR, "**", "*.webm"), recursive=True))
    if not videos:
        print("Koi video file nahi mili merge karne ke liye.")
        return

    n = len(videos)
    print(f"Total {n} videos mile. {SPEED}x fast low-quality grid bana rahe hain...", flush=True)

    # Agar sirf 1 video hai toh direct 3x fast + low quality MP4 bana do
    if n == 1:
        label = os.path.basename(videos[0]).replace(".webm", "").replace("'", "").replace(":", "-")
        cmd = [
            "ffmpeg", "-y", "-i", videos[0],
            "-vf", (
                f"setpts=PTS/{SPEED},fps=10,"
                f"scale={TILE_W}:{TILE_H}:force_original_aspect_ratio=decrease,"
                f"pad={TILE_W}:{TILE_H}:(ow-iw)/2:(oh-ih)/2,"
                f"drawtext=text='{label}':x=8:y=8:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.7"
            ),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "35",
            "-pix_fmt", "yuv420p", "-an", OUTPUT_FILE
        ]
        subprocess.run(cmd, check=True)
        print(f"Created {OUTPUT_FILE}")
        return

    # Multi-window grid (e.g., 2->2x1, 4->2x2, 6->3x2, 10->4x3)
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)

    cmd = ["ffmpeg", "-y"]
    for v in videos:
        cmd.extend(["-i", v])

    filter_parts = []
    layout_parts = []
    stack_inputs = []

    for idx, v in enumerate(videos):
        label = os.path.basename(v).replace(".webm", "").replace("'", "").replace(":", "-")
        filter_parts.append(
            f"[{idx}:v]setpts=PTS/{SPEED},fps=10,"
            f"scale={TILE_W}:{TILE_H}:force_original_aspect_ratio=decrease,"
            f"pad={TILE_W}:{TILE_H}:(ow-iw)/2:(oh-ih)/2,"
            f"drawtext=text='{label}':x=8:y=8:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.7[v{idx}]"
        )
        stack_inputs.append(f"[v{idx}]")

        col = idx % cols
        row = idx // cols
        x = col * TILE_W
        y = row * TILE_H
        layout_parts.append(f"{x}_{y}")

    xstack_filter = (
        f"{''.join(stack_inputs)}xstack=inputs={n}:layout={'|'.join(layout_parts)}:fill=black:shortest=0[outv]"
    )
    filter_parts.append(xstack_filter)

    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[outv]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "35",
        "-pix_fmt", "yuv420p", "-an", OUTPUT_FILE
    ])

    print("Running FFmpeg merge...", flush=True)
    subprocess.run(cmd, check=True)
    print(f"Successfully created {OUTPUT_FILE} ({cols}x{rows} grid, {SPEED}x fast)", flush=True)


if __name__ == "__main__":
    main()
    
