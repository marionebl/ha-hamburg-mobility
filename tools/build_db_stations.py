#!/usr/bin/env python3
"""Regenerate core/data/db_stations.csv.gz from the trainline-eu stations dataset (ODbL).

    curl -L -o /tmp/stations.csv https://raw.githubusercontent.com/trainline-eu/stations/master/stations.csv
    python3 tools/build_db_stations.py /tmp/stations.csv

Keeps rows with country DE and a db_id (the EVA/IBNR number); fields name, lat, lon, eva; coordinates rounded to 5
decimals. The gzip header carries no timestamp, so the output is reproducible.
"""
import csv
import gzip
import io
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "custom_components/hamburg_mobility/core/data/db_stations.csv.gz"


def build(src: pathlib.Path) -> list[tuple[str, str, str, str]]:
    rows = {}
    with open(src, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            eva = r["db_id"].strip()
            if r["country"] != "DE" or not eva.isdigit() or not r["latitude"] or not r["longitude"]:
                continue
            rows[eva] = (r["name"].strip(), f"{float(r['latitude']):.5f}", f"{float(r['longitude']):.5f}", eva)
    return sorted(rows.values(), key=lambda x: int(x[3]))


def main(src: str) -> None:
    rows = build(pathlib.Path(src))
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(["name", "lat", "lon", "eva"])
    w.writerows(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as gz:
        gz.write(buf.getvalue().encode("utf-8"))
    print(f"{len(rows)} stations, {OUT.stat().st_size} bytes -> {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
