"""The CLI's machine-readable output must survive legacy redirected stdout."""
import io
import json
import sys
import pytest
from aetheratlas.cli import emit

@pytest.mark.parametrize("encoding",["cp1252","ascii","utf-8"])
def test_emit_lossless_json_on_strict_console(monkeypatch,encoding):
    value={"title":"Offline installed wheel / Αθήνα","source":"Ελλάδα · 海","emoji":"🌍","nested":[{"name":"Θεσσαλονίκη"}]}
    raw=io.BytesIO()
    stream=io.TextIOWrapper(raw,encoding=encoding,errors="strict",newline="\n")
    monkeypatch.setattr(sys,"stdout",stream)
    try:
        emit(value)
        stream.flush()
        result=raw.getvalue().decode(encoding)
        assert json.loads(result)==value
        if encoding=="utf-8":
            assert "Αθήνα" in result
        else:
            assert "\\u0391" in result
    finally:
        stream.detach()
