"""Illustrative spherical plate-carree projection, authalic radius in metres."""
import json
import math
import sys

request=json.load(sys.stdin)
factor=6371007.1809*math.pi/180
if request["direction"]=="inverse":
    factor=1/factor
print(json.dumps({"coordinates":[[x*factor,y*factor] for x,y in request["coordinates"]]},allow_nan=False))
