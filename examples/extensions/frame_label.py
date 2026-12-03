"""Illustrative, source-neutral frame label overlay."""
import json
import sys

request=json.load(sys.stdin)
print(json.dumps({"elements":[{"kind":"rect","x":10,"y":10,"width":140,"height":32,"fill":"#25364a"},
    {"kind":"text","x":18,"y":31,"size":14,"text":"Frame "+str(request["frame"]),"fill":"#ffffff"}]}))
