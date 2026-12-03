"""Optional CUDA globe lighting experiment; CPU geography remains authoritative.

Only called explicitly, never from untrusted project data or default render jobs.
CuPy is installed separately by the operator. Hardware timing and numerical
parity must be observed before any acceleration claim.
"""
from io import BytesIO
from pathlib import Path
import math
import time

import numpy as np
from PIL import Image

from .globe import basis,sphere_image,shade_samples
from .project import atomic_write,canonical,fail,sha


def cuda_device(index):
    if type(index) is not int or not 0<=index<=255:
        fail("invalid CUDA device index")
    import cupy as cp
    count=cp.cuda.runtime.getDeviceCount()
    if index>=count:
        raise RuntimeError("requested CUDA device unavailable")
    props=cp.cuda.runtime.getDeviceProperties(index)
    name=props["name"]
    if isinstance(name,bytes):
        name=name.decode("utf-8",errors="replace")
    return cp,{"index":index,"name":str(name),"count":count,"cupy":cp.__version__,
               "driver":cp.cuda.runtime.driverGetVersion(),"runtime":cp.cuda.runtime.runtimeGetVersion()}


def gpu_sphere(size,camera,style,index):
    cp,device=cuda_device(index)
    with cp.cuda.Device(index):
        # Private pool, bounded for 128-row tiles; no process-global allocator change.
        pool=cp.cuda.MemoryPool()
        pool.set_limit(size=128*1024*1024)
        try:
            def shader(x,y,z,is_land,style):
                with cp.cuda.using_allocator(pool.malloc):
                    return cp.asnumpy(shade_samples(cp.asarray(x),cp.asarray(y),cp.asarray(z),
                                                    cp.asarray(is_land),style,xp=cp))
            result=sphere_image(size,camera,style,shader=shader)
            cp.cuda.runtime.deviceSynchronize()
            device["peak_retained_pool_bytes"]=pool.total_bytes()
            return result,device
        finally:
            pool.free_all_blocks()


def experiment(size,lon,lat,roll=0.,style="cinematic",*,backend="cpu",device=0,strict=False,repeats=3):
    if backend not in ("cpu","cuda"):
        fail("unknown globe compute backend")
    if type(device) is not int or not 0<=device<=255:
        fail("invalid CUDA device index")
    if type(repeats) is not int or not 1<=repeats<=5:
        fail("benchmark repeats outside 1–5")
    if type(size) is not int or not 64<=size<=1600 or style not in ("cinematic","engraved"):
        fail("invalid globe size or style")
    camera=basis(lon,lat,roll)
    # Warm the shared, pinned geographic data outside measured trials.
    from .globe import land
    land()
    cpu_ms=[]
    reference=None
    for _ in range(repeats):
        start=time.perf_counter()
        image=sphere_image(size,camera,style)
        cpu_ms.append((time.perf_counter()-start)*1000)
        if reference is not None and not np.array_equal(reference,image):
            fail("nondeterministic CPU globe")
        reference=image
    result=reference
    proof={"requested_backend":backend,"actual_backend":"cpu","device":None,
           "cpu_ms":cpu_ms,"cuda_ms":[],"parity":None,"fallback_reason":None,
           "size":size,"center":[lon,lat],"roll":roll,"style":style,
           "qualification":"Experimental globe lighting only; CPU projection and geographic polygon classification unchanged."}
    if backend=="cuda":
        try:
            candidate=None
            timings=[]
            error_max=0
            for _ in range(repeats):
                start=time.perf_counter()
                image,info=gpu_sphere(size,camera,style,device)
                timings.append((time.perf_counter()-start)*1000)
                if image.shape!=reference.shape or image.dtype!=np.uint8 or not np.array_equal(image[:,:,3],reference[:,:,3]):
                    raise RuntimeError("CUDA globe dimensions or alpha parity failed")
                error=int(np.abs(image.astype(np.int16)-reference.astype(np.int16)).max())
                if error>1:
                    raise RuntimeError(f"CUDA RGB parity exceeded one level: {error}")
                if candidate is not None and not np.array_equal(candidate,image):
                    raise RuntimeError("CUDA globe is nondeterministic")
                candidate=image
                error_max=max(error_max,error)
            proof.update(actual_backend="cuda",device=info,cuda_ms=timings,
                         parity={"max_channel_error":error_max,"alpha_exact":True})
            result=candidate
        except Exception as exc:
            if strict:
                raise RuntimeError(f"CUDA experiment failed: {exc}") from exc
            proof["fallback_reason"]=f"{type(exc).__name__}: {exc}"
    stream=BytesIO()
    Image.fromarray(result).save(stream,format="PNG")
    png=stream.getvalue()
    proof["png_sha256"]=sha(png)
    return png,proof


def configure(sub):
    p=sub.add_parser("gpu-globe",help="explicit experimental CPU/CUDA globe lighting comparison")
    p.add_argument("--size",type=int,default=720)
    p.add_argument("--longitude",type=float,default=20.)
    p.add_argument("--latitude",type=float,default=35.)
    p.add_argument("--roll",type=float,default=0.)
    p.add_argument("--style",choices=["cinematic","engraved"],default="cinematic")
    p.add_argument("--backend",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--device",type=int,default=0)
    p.add_argument("--strict",action="store_true")
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--out",type=Path,required=True)


def execute(args):
    sidecar=args.out.with_suffix(args.out.suffix+".json")
    if args.out.exists() or sidecar.exists():
        fail("globe experiment output exists")
    data,proof=experiment(args.size,args.longitude,args.latitude,args.roll,args.style,
                          backend=args.backend,device=args.device,strict=args.strict,repeats=args.repeats)
    atomic_write(args.out,data,overwrite=False)
    atomic_write(sidecar,canonical(proof),overwrite=False)
    return proof
