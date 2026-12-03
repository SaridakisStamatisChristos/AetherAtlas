"""Produce portable map media, without importing optional consumers."""
from pathlib import Path
from .exchange import plate,clip

def configure(sub):
    p=sub.add_parser("exchange",help="versioned map plate and clip exchange")
    cmds=p.add_subparsers(dest="exchange_command",required=True)
    s=cmds.add_parser("plate");s.add_argument("workspace");s.add_argument("--out",type=Path,required=True)
    s.add_argument("--frame",type=int,default=0);s.add_argument("--hold-frames",type=int,default=1)
    s.add_argument("--profile",choices=["native","low","draft","hd","4k"],default="hd")
    s.add_argument("--cinematic",action="store_true");s.add_argument("--transparent",action="store_true")
    s=cmds.add_parser("clip");s.add_argument("manifest",type=Path);s.add_argument("--out",type=Path,required=True);s.add_argument("--cinematic",action="store_true")
def execute(a):
    if a.exchange_command=="plate":return plate(a.workspace,a.out,frame=a.frame,profile=a.profile,cinematic=a.cinematic,transparent=a.transparent,hold_frames=a.hold_frames)
    return clip(a.manifest,a.out,cinematic=a.cinematic)
