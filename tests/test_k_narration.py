import numpy as np
import pytest
from aetheratlas.local_narration import make_lock,verify_lock,schedule,RATE
from aetheratlas.script_plan import read_script
from aetheratlas.project import canonical,AtlasError

def draft():
    return read_script({"id":"voice","title":"Voice timing fixture","fps":24,"frames":72,
        "beats":[{"id":"a","start_frame":0,"end_frame":48,"source_frame":0,"caption":"Map","narration":"Local illustrative map.",
            "source_ids":["s"],"status":"illustrative"},{"id":"b","start_frame":48,"end_frame":72,"source_frame":0,"caption":"End","narration":"","source_ids":["s"],"status":"illustrative"}]})

def test_exact_audio_slots_and_overflow():
    raw=np.full(12501,.1)
    audio,rows,srt=schedule(draft(),lambda text:(raw,RATE))
    assert len(audio)==72000 and rows[0]["speech_samples"]==12501 and rows[0]["speech_end_frame"]==13
    assert np.all(audio[:12501]!=0) and not audio[12501:].any()
    assert "00:00:00,541" in srt and "Local illustrative map." in srt
    with pytest.raises(AtlasError,match="exceeds"):schedule(draft(),lambda t:(np.ones(48001)*.1,RATE))
    with pytest.raises(AtlasError,match="silent"):schedule(draft(),lambda t:(np.zeros(12),RATE))

def test_hash_lock_missing_or_changed_and_languages(tmp_path):
    (tmp_path/"model.onnx").write_bytes(b"fixture");(tmp_path/"voices.bin").write_bytes(b"fixture voice")
    args={"model":"model.onnx","voices":"voices.bin","language":"en-us","voice":"af_heart","model_source":"fixture","model_license":"fixture","voices_source":"fixture","voices_license":"fixture"}
    lock=make_lock(tmp_path,**args);p=tmp_path/"lock.json";p.write_bytes(canonical(lock))
    assert verify_lock(p)[0]==lock
    with pytest.raises(ValueError):make_lock(tmp_path,**{**args,"language":"el","voice":"af_heart"})
    (tmp_path/"voices.bin").write_bytes(b"tamper")
    with pytest.raises(AtlasError,match="checksum"):verify_lock(p)
    (tmp_path/"voices.bin").unlink()
    with pytest.raises(AtlasError,match="missing"):verify_lock(p)
