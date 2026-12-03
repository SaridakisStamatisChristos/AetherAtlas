"""Portable director smoke: exercise actual CLI, then verify both emitted movies."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys

from aetheratlas.project import canonical, file_sha
from aetheratlas.scene import Atlas
from aetheratlas.video import checked_video
from aetheratlas.segment import read_segment


def cli(*args):
    return subprocess.run([sys.executable, "-m", "aetheratlas.cli", *map(str, args)],
                          check=True, stdout=subprocess.PIPE, text=True, encoding="utf-8").stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ["PROJ_NETWORK"] = "OFF"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    cli("doctor")
    root = out / "map"
    cli("new", root, "--template", "mediterranean-passages")
    # Use the actual validated project structure and retain all source IDs.
    # Shorten the generated template coherently to two seconds (48 frames).
    project_path = root / "project.json"
    data = json.loads(project_path.read_bytes())
    original_frames = data["settings"]["frames"]
    frames = 48
    data["settings"]["width"] = 640
    data["settings"]["height"] = 360
    data["settings"]["frames"] = frames
    scene = data["scenes"][0]
    assert len(data["scenes"]) == 1 and scene["start_frame"] == 0
    scene["end_frame"] = frames
    for track in scene["tracks"]:
        for key in track["keys"]:
            key["frame"] = round(key["frame"] * (frames - 1) / (original_frames - 1))
        assert len({k["frame"] for k in track["keys"]}) == len(track["keys"])
    for overlay in scene["overlays"]:
        overlay["start_frame"] = min(frames - 1, round(overlay["start_frame"] * frames / original_frames))
        overlay["end_frame"] = max(overlay["start_frame"] + 1,
                                   min(frames, round(overlay["end_frame"] * frames / original_frames)))
    project_path.write_bytes(canonical(data))
    cli("validate", root, "--strict")
    cli("render", root, "--frame", 0, "--profile", "low", "--out", out / "opening.png")
    cli("render", root, "--frame", frames - 1, "--profile", "low", "--out", out / "closing.png")
    assert file_sha(out / "opening.png") != file_sha(out / "closing.png")
    cli("video", root, "--profile", "low", "--resume")
    segment_path = next((root / "exports").glob("*.segment.json"))
    segment = read_segment(segment_path)
    assert segment.frames == frames and segment.fps.numerator == 24 * segment.fps.denominator
    animated_mp4 = segment_path.parent / segment.mp4
    checked_video(animated_mp4, 640, 360, 24, frames)
    atlas = Atlas(root)
    beats = []
    for i, source_frame in enumerate((0, frames - 1)):
        meta = atlas.compile(source_frame, "low").metadata
        beats.append({"id": f"beat-{i}", "start_frame": i * 24, "end_frame": (i + 1) * 24,
                      "source_frame": source_frame, "caption": f"Illustrative map view {i + 1}",
                      "narration": "", "source_ids": meta["source_ids"], "status": "illustrative"})
    story = out / "story.json"
    story.write_bytes(canonical({"schema_version": 1, "id": "director-smoke", "title": "Illustrative map study",
        "fps": 24, "frames": frames, "kind": "map", "profile": "low", "beats": beats}))
    lint = json.loads(cli("script", "lint", story, root))
    assert lint["frames"] == frames
    film = out / "script-film"
    cli("script", "movie", story, root, "--profile", "low", "--out", film, "--resume")
    manifest = json.loads((film / "manifest.json").read_bytes())
    assert manifest["frames"] == frames and manifest["fps"] == 24
    checked_video(film / "film.mp4", 640, 360, 24, frames)
    for name, digest in manifest["files"].items():
        assert file_sha(film / name) == digest
    report = {"animated_map": str(animated_mp4.relative_to(out)), "script_movie": "script-film/film.mp4",
              "frames_each": frames, "fps": 24, "width": 640, "height": 360,
              "audio": "not requested: silent smoke", "animated_sha256": file_sha(animated_mp4),
              "script_sha256": file_sha(film / "film.mp4"), "source_qualification": "illustrative",
              "verification": "CLI strict validation, real MP4 export, exact PTS and manifest hashes",
              "vendor_session": "not executed; provider-neutral CLI workflow only"}
    (out / "director-evidence.json").write_bytes(canonical(report))
    print("ATLAS_DIRECTOR " + json.dumps(report, ensure_ascii=True))


if __name__ == "__main__":
    main()
