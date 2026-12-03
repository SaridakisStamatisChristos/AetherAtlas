from io import BytesIO
from PIL import Image
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.render import render_frame
from aetheratlas.video import executable,video_filter
import subprocess
import pytest

def test_transparent_overlay(tmp_path):
    a=Atlas(create_example(tmp_path/"atlas",seconds=1))
    scene=a.compile(0,"draft",transparent=True)
    img=Image.open(BytesIO(render_frame(scene.display))).convert("RGBA")
    assert img.getpixel((0,0))[3]==0
    assert img.getchannel("A").getextrema()==(0,255)
    assert scene.metadata["transparent"] is True

def test_real_srgb_transfer(tmp_path):
    p=tmp_path/"gray.png"
    Image.new("RGB",(16,16),(128,128,128)).save(p)
    raw=subprocess.check_output([executable("ffmpeg"),"-v","error","-i",str(p),"-vf",video_filter(),"-frames:v","1","-f","rawvideo","-pix_fmt","yuv420p","-"])
    x=128/255
    linear=((x+.055)/1.055)**2.4
    transfer=1.099*linear**.45-.099
    expected=round(16+219*transfer)
    assert raw[0]==pytest.approx(expected,abs=2)
    assert raw[256]==pytest.approx(128,abs=2)
