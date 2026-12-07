import argparse
import csv
import io
import math
from datetime import datetime,timedelta
from pathlib import Path
from zipfile import ZipFile

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("archive")
    args=parser.parse_args()
    with ZipFile(args.archive) as outer:
        inner=outer.read(next(n for n in outer.namelist() if n.endswith(".zip")))
    rows=[]
    with ZipFile(io.BytesIO(inner)) as archive:
        for d,station in enumerate(("Aotizhongxin","Changping","Dingling")):
            name=next(n for n in archive.namelist() if station in n and n.endswith(".csv") and not n.startswith("__MACOSX"))
            series=[]
            last=None
            with archive.open(name) as binary:
                for r in csv.DictReader(io.TextIOWrapper(binary,encoding="utf-8-sig")):
                    try:
                        pm,pm10,temp,dew=map(float,(r[k] for k in ("PM2.5","PM10","TEMP","DEWP")))
                    except ValueError:
                        series.clear()
                        last=None
                        continue
                    stamp=datetime(*(int(r[k]) for k in ("year","month","day","hour")))
                    if last and stamp-last!=timedelta(hours=1):
                        series.clear()
                    rh=100*math.exp(17.625*dew/(243.04+dew)-17.625*temp/(243.04+temp))
                    series.append(dict(device=d,timestamp=stamp.isoformat(),source=f"UCI Beijing {station} hourly; derived RH",
                                       pm=pm,pm10=pm10,temperature=temp,humidity=round(rh,2),dew_point=dew))
                    last=stamp
                    if len(series)==48: break
            if len(series)!=48:
                raise ValueError(f"Missing complete window at {station}")
            rows.extend(series)
    Path("replay").mkdir(exist_ok=True)
    with Path("replay/beijing_hourly.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print("Historical rows",len(rows))
if __name__=="__main__":
    main()
