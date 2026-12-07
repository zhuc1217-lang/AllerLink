"""Aggregate completed runs; no synthetic result fabrication. One row per policy/profile/device count/battery/threshold."""
import csv,json,statistics
from pathlib import Path
from collections import defaultdict
root=Path('results'); groups=defaultdict(list)
for p in root.glob('*.json'):
    if p.name in ('model_report.json','proxy-profile.json'): continue
    r=json.loads(p.read_text());
    if r.get('stopped'): continue
    c=r['config']; k=tuple(c[x] for x in ('policy','profile','devices','battery','threshold','duration')); groups[k].append(r)
if not groups: raise SystemExit('No completed experiment JSON files.')
rows=[]
for k,rs in sorted(groups.items()):
    row=dict(zip(('policy','profile','devices','battery','threshold','duration'),k)); row['runs']=len(rs); row['unique_seeds']=len({r['config']['seed'] for r in rs})
    for scope in ('local','remote'):
        for metric in ('deadline_rate','mean_s','p95_s','missed'):
            vals=[r[scope][metric] for r in rs if r[scope][metric] is not None and not(scope=='local' and k[0]=='fixed_cloud')]
            row[f'{scope}_{metric}_mean']=statistics.mean(vals) if vals else ''; row[f'{scope}_{metric}_sd']=statistics.stdev(vals) if len(vals)>1 else ''
    row['payload_bytes_mean']=statistics.mean(r['payload_bytes'] for r in rs); row['samples_mean']=statistics.mean(r['samples'] for r in rs); rows.append(row)
with (root/'summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print('Saved results/summary.csv')


