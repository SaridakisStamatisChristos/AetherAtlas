"""Local, dependency-free reader of AetherAtlas exchange schema v1."""
from .contract import Bundle,load,ExchangeError,frame_alignment
__all__=["Bundle","load","ExchangeError","frame_alignment"]
