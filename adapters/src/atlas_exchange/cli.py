"""Inspect portable exchange data without importing the Atlas engine."""
import argparse,json,sys
from .contract import load,frame_alignment,ExchangeError
from fractions import Fraction

def main(argv=None):
    p=argparse.ArgumentParser(prog="atlas-exchange")
    sub=p.add_subparsers(dest="command",required=True)
    q=sub.add_parser("verify");q.add_argument("bundle")
    q=sub.add_parser("align");q.add_argument("bundle");q.add_argument("--fps",required=True);q.add_argument("--start",type=int,default=0)
    a=p.parse_args(argv)
    try:
        b=load(a.bundle)
        value=b.manifest if a.command=="verify" else frame_alignment(b,Fraction(a.fps),start_frame=a.start)
        print(json.dumps(value,ensure_ascii=True,indent=2));return 0
    except (ExchangeError,OSError,ValueError) as e:print(str(e),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
