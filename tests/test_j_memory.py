"""Exercise the actual native process memory counter, including x64 Windows."""
import importlib.util
from pathlib import Path

def test_peak_rss_real_process():
    path=Path(__file__).resolve().parents[1]/"tools"/"cinema_evidence.py"
    spec=importlib.util.spec_from_file_location("cinema_evidence",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    before=module.peak_rss()
    # Touch a real allocation; process peak must remain positive and monotone.
    allocation=bytearray(4*1024*1024)
    for i in range(0,len(allocation),4096):allocation[i]=1
    after=module.peak_rss()
    assert isinstance(before,int) and before>0
    assert isinstance(after,int) and after>=before
    assert allocation[-4096]==1
