import shutil
import wave
import pytest
from aetheratlas.cinema_demo import create_demo
from aetheratlas.cinematic import Cinema,CinemaStore
from aetheratlas.cinema_movie import compose,shot_identity,engine_identity
from aetheratlas.project import file_sha,AtlasError
from aetheratlas.video import checked_video

@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),reason="requires FFmpeg")
def test_short_movie_resume_selective_and_chapter(tmp_path):
    root=tmp_path/"w";film,rev=create_demo(root,seconds=1)
    # Bounded short actual clips; static first shot plus small varying sample.
    for c in film.chapters:
        for s in c.shots:s.frames=4;s.camera.keys=s.camera.keys[:1]
    film.settings.frames=16
    with wave.open(str(root/"sound.wav"),"wb") as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(48000);f.writeframes(bytes(48000*2))
    film.narration="sound.wav"
    film,rev=CinemaStore(root).save(film,rev)
    out=tmp_path/"first";a=compose(root,out,"low",resume=True)
    assert a["frames"]==16 and a["audio"] and a["width"]==640
    checked_video(out/"film.mp4",640,360,24,16)
    assert compose(root,out,"low",resume=True)==a
    second=compose(root,tmp_path/"second","low",resume=True)
    assert all(v["reused"] for s in second["shots"] for v in s["chunks"])
    film.chapters[1].shots[0].title="Changed archive title"
    film,rev=CinemaStore(root).save(film,rev)
    third=compose(root,tmp_path/"third","low",resume=True)
    assert [all(v["reused"] for v in s["chunks"]) for s in third["shots"]]==[True,True,False,True]
    # Hash failure must rerender exactly the corrupted chunk, not trust metadata.
    key=third["shots"][0]["input_sha256"]
    (root/"cache"/"cinema"/key/"chunk-000000.mp4").write_bytes(b"corrupt")
    fourth=compose(root,tmp_path/"fourth","low",resume=True,chapter="earth-chapter")
    assert fourth["frames"]==8 and not fourth["shots"][0]["chunks"][0]["reused"] and fourth["shots"][1]["chunks"][0]["reused"]
    with pytest.raises(AtlasError):compose(root,out,"low",resume=True)


def test_concat_cumulative_microseconds():
    from fractions import Fraction
    from aetheratlas.cinema_movie import concat_list
    counts=[1,4,7,5]*100
    lines=concat_list(counts,24).decode("ascii").splitlines()
    durations=[Fraction(s.split()[1]) for s in lines if s.startswith("duration ")]
    total=0;frames=0
    for d,n in zip(durations,counts):
        total+=d;frames+=n
        assert abs(total-Fraction(frames,24))<=Fraction(1,2_000_000)
