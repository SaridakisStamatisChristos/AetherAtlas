from pathlib import Path
from aetheratlas.demo import EXAMPLES
from aetheratlas.scene import Atlas
from aetheratlas.render import render_frame

for name in EXAMPLES:
    atlas=Atlas(Path("examples")/name)
    for frame in sorted({0,atlas.project.settings.frames//2,atlas.project.settings.frames-1}):
        scene=atlas.compile(frame,"draft")
        assert render_frame(scene.display).startswith(b"\x89PNG")
    print(f"Committed offline example verified: {name}")
