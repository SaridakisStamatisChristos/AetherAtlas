from io import BytesIO
import numpy as np
import pytest
from PIL import Image
from aetheratlas import gpu_globe
from aetheratlas.globe import basis,sphere_image
from aetheratlas.project import AtlasError
from aetheratlas.cli import main


def test_cpu_and_fallback(tmp_path,monkeypatch):
    def unavailable(*args):
        raise ImportError("injected CUDA unavailable")
    monkeypatch.setattr(gpu_globe,"gpu_sphere",unavailable)
    cpu,proof=gpu_globe.experiment(64,20,35,repeats=1)
    assert proof["actual_backend"]=="cpu"
    expected=sphere_image(64,basis(20,35))
    assert np.array_equal(np.asarray(Image.open(BytesIO(cpu))),expected)
    fallback,report=gpu_globe.experiment(64,20,35,backend="cuda",repeats=1)
    assert fallback==cpu
    assert report["actual_backend"]=="cpu" and report["fallback_reason"]
    with pytest.raises(RuntimeError,match="CUDA experiment failed"):
        gpu_globe.experiment(64,20,35,backend="cuda",strict=True,repeats=1)
    out=tmp_path/"globe.png"
    assert main(["gpu-globe","--size","64","--backend","cuda","--repeats","1","--out",str(out)])==0
    assert out.read_bytes()==cpu


def test_reject_bad_candidate(monkeypatch):
    def mismatch(size,camera,style,index):
        return np.zeros((size,size,4),dtype=np.uint8),{"injected":True}
    monkeypatch.setattr(gpu_globe,"gpu_sphere",mismatch)
    _,proof=gpu_globe.experiment(64,20,35,backend="cuda",repeats=1)
    assert proof["actual_backend"]=="cpu"
    assert "alpha parity" in proof["fallback_reason"]


def test_cuda_real_if_available():
    try:
        gpu_globe.cuda_device(0)
    except Exception as exc:
        pytest.skip(f"actual CUDA hardware/dependency unavailable: {exc}")
    _,proof=gpu_globe.experiment(128,20,35,backend="cuda",strict=True,repeats=2)
    assert proof["actual_backend"]=="cuda"
    assert proof["parity"]["max_channel_error"]<=1
    assert proof["parity"]["alpha_exact"]
    print(proof)


@pytest.mark.parametrize("kwargs",[{"device":-1},{"device":True},{"repeats":0},{"backend":"fake"}])
def test_invalid_parameters(kwargs):
    with pytest.raises(AtlasError):
        gpu_globe.experiment(64,20,35,**kwargs)
