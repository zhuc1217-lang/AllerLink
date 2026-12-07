"""Compute seed-paired descriptive comparisons and render communication findings."""
import csv
import statistics
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .publish_results import matrix, rows

def main():
    records=rows()
    out=Path("figures")
    out.mkdir(exist_ok=True)
    def font(size):
        for name in ("C:/Windows/Fonts/segoeui.ttf","DejaVuSans.ttf"):
            try: return ImageFont.truetype(name,size)
            except OSError: pass
        return ImageFont.load_default()
    img=Image.new("RGB",(1380,780),"white")
    draw=ImageDraw.Draw(img)
    draw.text((50,34),"Event delivery and uplink cost",font=font(37),fill="#163e31")
    draw.text((50,97),"Mean across matched environment seeds  |  3 virtual nodes  |  5-second deadline",font=font(21),fill="#415660")
    for i,profile in enumerate(("normal","severe","offline")):
        block=matrix(records,profile)
        x=50+i*445
        draw.text((x,169),profile.capitalize(),font=font(28),fill="#153d30")
        for j,r in enumerate(block):
            y=234+j*93
            draw.text((x,y),r["name"],font=font(21),fill="#142f40")
            draw.rectangle((x,y+38,x+190,y+51),fill="#e3eae6")
            if r["deadline"]>0:draw.rectangle((x,y+38,x+190*r["deadline"],y+51),fill="#236847")
            draw.text((x+205,y+26),f"{r['deadline']:.0%}   {r['payload']/1000:.1f} kB",font=font(19),fill="#142f40")
    draw.text((50,722),"Bars: probability of timely application ACK. Labels also show submitted uplink payload per run (decimal kB).",font=font(20),fill="#415660")
    img.save(out/"mqtt-comparison.png")
    pairs=[]
    for name,a,b,seeds in [("guarded comparison","adaptive","adaptive_guarded",range(11,16)),
                            ("ML assistance","adaptive_guarded","ml",(101,102))]:
        for p in ("normal","severe","offline","dynamic"):
            for seed in seeds:
                match=[r for r in records if int(r["seed"])==seed and r["profile"]==p and int(r["devices"])==3]
                baseline=next((r for r in match if r["policy"]==a),None)
                alternative=next((r for r in match if r["policy"]==b),None)
                if not baseline or not alternative:continue
                pairs.append(dict(comparison=name,baseline=a,alternative=b,profile=p,seed=seed,
                                  delta_local=float(alternative["local_rate"])-float(baseline["local_rate"]),
                                  delta_ack_deadline=float(alternative["ack_deadline"])-float(baseline["ack_deadline"]),
                                  delta_payload_B=float(alternative["uplink_payload_B"])-float(baseline["uplink_payload_B"])))
    if pairs:
        with (out/"paired-differences.csv").open("w",newline="") as stream:
            w=csv.DictWriter(stream,fieldnames=pairs[0]);w.writeheader();w.writerows(pairs)

if __name__=="__main__":
    main()
