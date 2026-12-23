#!/usr/bin/env python3
"""Import non-private eligibility and model fields exported from Excel."""
import argparse,json
from pathlib import Path
from update import DATA,read,dump,publish,now
def main():
 p=argparse.ArgumentParser();p.add_argument('exported_json');a=p.parse_args()
 old=read(DATA/'profiles.json');new=json.loads(Path(a.exported_json).read_text(encoding='utf-8-sig'))
 if new['season']!=old['season']:raise SystemExit('Season rollover requires new baseline.')
 if len(set(str(x['id']) for x in new['players']))!=len(new['players']):raise SystemExit('Duplicate ID.')
 ids={x['id'] for x in new['players']};prior={x['id'] for x in old['players']}
 if not prior.issubset(ids):raise SystemExit('Missing players: verify export before replacing profiles.')
 new['teams']=old['teams'];dump(DATA/'profiles.json',new)
 s=read(DATA/'snapshot.json');publish(new,s,now(),'eligibility/model refreshed; stats dates unchanged',[],0,0)
 print(f"Synchronized {len(ids)} profiles; new athletes require matched feed statistics.")
if __name__=='__main__':main()
