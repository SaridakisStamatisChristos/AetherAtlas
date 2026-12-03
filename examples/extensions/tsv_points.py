"""Trusted example: convert UTF-8 TSV id, longitude, latitude, label to GeoJSON."""
import csv
import io
import json
import sys

reader=csv.DictReader(io.TextIOWrapper(sys.stdin.buffer,encoding="utf-8",newline=""),delimiter="\t")
if reader.fieldnames!=["id","longitude","latitude","label"]:
    raise ValueError("unexpected TSV columns")
features=[]
for row in reader:
    if None in row or any(v is None for v in row.values()):
        raise ValueError("invalid row width")
    features.append({"type":"Feature","id":row["id"],"properties":{"name":row["label"]},
        "geometry":{"type":"Point","coordinates":[float(row["longitude"]),float(row["latitude"])]}})
print(json.dumps({"type":"FeatureCollection","features":features},allow_nan=False,ensure_ascii=True))
