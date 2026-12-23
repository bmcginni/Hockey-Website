#!/usr/bin/env python3
"""Hourly, cumulative-season hockey refresh. No source access unless configured."""
from __future__ import annotations
import argparse,csv,datetime as dt,html,io,json,math,os,re,sys,time,urllib.request
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/'data'
def now(): return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def dump(p,obj):
    tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8'); tmp.replace(p)
def num(v):
    if v is None or str(v).strip() in ('','—','-','N/A','None'):return None
    n=float(str(v).strip().replace('%',''));return n if math.isfinite(n) else None
def integer(v):
    n=num(v)
    if n is None:return None
    if n!=int(n):raise ValueError('Expected integer')
    return int(n)
def minutes(v):
    if v is None:return None
    s=str(v).strip()
    if ':' in s:
        m,sec=s.split(':',1); m=int(m);sec=int(sec)
        if m<0 or not 0<=sec<60:raise ValueError('Invalid minute:second')
        return m+sec/60
    return num(s)
def sv(v):
    n=num(v)
    return n/100 if n is not None and n>1 else n
def norm(s):return ''.join(c.casefold() for c in str(s) if c.isalnum())
def season_date(s):
    return dt.date.fromisoformat(str(s)[:10]).isoformat()

class Tables(HTMLParser):
    """Extract cell text and links, supporting multiple tables and header variants."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.tables=[];self.depth=0;self.table=None;self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table=[]
        elif self.depth==1 and tag=='tr':self.row=[]
        elif self.depth==1 and tag in ('td','th') and self.row is not None:self.cell={'text':'','hrefs':[]}
        elif self.depth==1 and self.cell is not None and tag=='a' and a.get('href'):self.cell['hrefs'].append(a['href'])
        elif self.depth==1 and self.cell is not None and tag=='br':self.cell['text']+=' '
    def handle_data(self,data):
        if self.cell is not None and self.depth==1:self.cell['text']+=data
    def handle_endtag(self,tag):
        if self.depth==1 and tag in ('td','th') and self.cell is not None:
            self.cell['text']=' '.join(self.cell['text'].split());self.row.append(self.cell); self.cell=None
        elif self.depth==1 and tag=='tr' and self.row is not None:
            if self.row:self.table.append(self.row)
            self.row=None
        elif tag=='table' and self.depth:
            if self.depth==1 and self.table:self.tables.append(self.table);self.table=None
            self.depth-=1
def parse_team(page,school,profiles,season,source,as_of):
    parser=Tables();parser.feed(page)
    sy=f'{season}-{str(season+1)[-2:]}'
    if sy not in re.sub('[‐‑–—]','-',page) and str(season)+str(season+1) not in page:
        raise ValueError('Cannot establish the requested season')
    roster=[p for p in profiles if p['school']==school];byid={p['id']:p for p in roster}
    errors=[];skaters={};goalies={};team_gp=None; found={'scoring':False,'goalie':False}
    def getid(cell,goalie=False):
        ids={m.group(1) for href in cell['hrefs'] for m in re.finditer(r'/players/[^?#]*/(\d+)(?:[/?#]|$)',href)}
        if ids:
            hit=ids & byid.keys()
            if len(hit)==1:return next(iter(hit))
            errors.append('Unknown or ambiguous linked ID: '+cell['text']);return None
        name=cell['text'].split(',')[0]
        candidates=[p['id'] for p in roster if norm(p['name'])==norm(name) and ((p['pos']=='G') if goalie else True)]
        if len(candidates)==1:return candidates[0]
        errors.append('Unmatched name: '+cell['text']);return None
    for t in parser.tables:
        headers=None;mode=None
        for row in t:
            vals=[c['text'] for c in row]; cols=[norm(v) for v in vals]
            if 'gp' in cols and ('pts' in cols or 'sv' in cols and ('min' in cols or 'sv' in cols)):
                if 'pts' in cols:mode='scoring'
                elif 'sv' in cols and 'min' in cols:mode='goalie'
                else:continue
                headers=cols; found[mode]=True;continue
            if not headers or len(vals)<len(headers):continue
            # SV and SV% normalize alike; prefer exact header by order for goalies.
            def val(k,default=None):
                return vals[headers.index(k)] if k in headers else default
            name=vals[0].upper()
            if name in ('TOTAL','TOTALS'):
                if mode=='scoring':team_gp=integer(val('gp'))
                continue
            if 'gp' not in headers:continue
            gp=integer(val('gp'))
            if gp is None:continue
            pid=getid(row[0],mode=='goalie')
            if pid is None:continue
            if mode=='scoring':
                if byid[pid]['pos']=='G':continue
                toi=minutes(val('toig')); status='Reported TOI/G'
                if toi is None or (toi==0 and gp>0):toi=None;status='TOI unavailable or reported 0:00'
                if pid in skaters:raise ValueError('Duplicate skater ID '+pid)
                skaters[pid]=dict(gp=gp,goals=integer(val('g')),assists=integer(val('a')),points=integer(val('pts')),sv_pct=None,avg_toi_min=toi,goalie_minutes=None,toi_status=status)
            else:
                raw_sv=vals[max(i for i,c in enumerate(headers) if c=='sv')]
                total=minutes(val('min')); avg=total/gp if total is not None and gp else None
                if pid in goalies:raise ValueError('Duplicate goalie ID '+pid)
                goalies[pid]=dict(gp=gp,goals=None,assists=None,points=None,sv_pct=sv(raw_sv),avg_toi_min=avg,goalie_minutes=total,toi_status='Goalie minutes / GP' if avg is not None else 'Goalie minutes unavailable')
    if not all(found.values()) or not team_gp or not skaters or not goalies:raise ValueError('Missing scoring, goaltending or team totals; no update applied')
    records=[dict(id=pid,school=school,season=season,team_gp=team_gp,as_of=as_of,source=source,**r) for pid,r in {**skaters,**goalies}.items()]
    if len(records)<len(roster)*.7:raise ValueError(f'Only {len(records)} of {len(roster)} players matched; possible source layout/roster change')
    return records,errors

def http(url,token=None):
    if not url.startswith('https://'):raise ValueError('Use HTTPS feed URL')
    h={'User-Agent':'Tommies-Hockey-Stats-Updater/1.0 (authorized data access)','Accept':'text/html, text/csv, application/json'}
    if token:h['Authorization']='Bearer '+token
    with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=35) as r:
        if r.status!=200:raise ValueError(f'HTTP {r.status}')
        return r.read(12_000_000).decode('utf-8-sig')
def parse_csv(s):
    rs=list(csv.DictReader(io.StringIO(s)));return [dict(r,id=r.get('id') or r.get('player_id')) for r in rs]
def collect(args,profile):
    if args.local_feed:return parse_csv(Path(args.local_feed).read_text(encoding='utf-8-sig')),[]
    provider=os.getenv('DATA_PROVIDER','').lower()
    if provider=='feed':
        url=os.environ['STATS_FEED_URL'];return parse_csv(http(url,os.getenv('STATS_FEED_TOKEN'))),[]
    if provider!='chn':raise ValueError('Configure an authorized feed or CHN provider before live refresh')
    if os.getenv('CHN_ACCESS_ALLOWED','').lower()!='true':raise ValueError('CHN automated data access and redistribution permission must be confirmed first')
    rows=[];issues=[];checked=dt.datetime.now(dt.timezone.utc).date().isoformat()
    for school,team in sorted(profile['teams'].items()):
        if args.school and school!=args.school:continue
        url=f"https://www.collegehockeynews.com/stats/team/{team['slug']}/{team['team_id']}/overall,{profile['season']}{profile['season']+1}"
        try:
            r,w=parse_team(http(url),school,profile['players'],profile['season'],url,checked);rows+=r;issues.extend(f'{school}: {x}' for x in w)
        except Exception as e:issues.append(f'{school}: {e}')
        time.sleep(2.0)
    return rows,issues
def validate(r,p,season):
    if integer(r.get('season'))!=season:raise ValueError('Wrong season')
    if r.get('school')!=p['school']:raise ValueError('School mismatch: review roster change')
    gp,tgp=integer(r.get('gp')),integer(r.get('team_gp'))
    if gp is None or tgp is None or not 0<=gp<=tgp<=100 or tgp==0:raise ValueError('Invalid GP')
    pos=p['pos'];points=integer(r.get('points'));g=integer(r.get('goals'));a=integer(r.get('assists'));save=sv(r.get('sv_pct'));toi=minutes(r.get('avg_toi_min'));gm=minutes(r.get('goalie_minutes'))
    if pos=='G':points=g=a=None
    elif points is None or points<0:raise ValueError('Missing/invalid skater points')
    if g is not None and a is not None and (g<0 or a<0 or g+a!=points):raise ValueError('Goals + assists do not reconcile')
    if save is not None and not 0<=save<=1:raise ValueError('Invalid save percentage')
    if gm is not None and gm<0:raise ValueError('Invalid goalie minutes')
    if toi is not None and not 0<=toi<=150:raise ValueError('Invalid TOI')
    if pos=='G' and gm is not None and gp:toi=gm/gp
    if pos!='G' and toi==0 and gp>0:toi=None
    if gp==0:toi=None
    if toi is not None and not 0<=toi<=150:raise ValueError('Invalid calculated TOI')
    as_of=season_date(r['as_of'])
    if as_of < f'{season}-07-01' or as_of>f'{season+1}-07-01' or as_of > dt.datetime.now(dt.timezone.utc).date().isoformat():raise ValueError('Invalid or future snapshot date')
    return dict(id=p['id'],school=p['school'],season=season,gp=gp,team_gp=tgp,points=points,goals=g,assists=a,sv_pct=save if pos=='G' else None,avg_toi_min=toi,goalie_minutes=gm if pos=='G' else None,as_of=as_of,source=str(r.get('source') or 'Authorized stats feed'),toi_status=('Goalie minutes / GP' if pos=='G' and gm is not None else 'Reported TOI/G') if toi is not None else 'TOI unavailable; no TOI adjustment',freshness='verified')
def score(p,s,C):
    if p['eligibility'] not in ('Eligible','Estimated eligible'):return None,'No eligibility' if p['eligibility'] in ('No eligibility','Estimated exhausted') else 'Eligibility review'
    g=s['gp']/s['team_gp'] if s['team_gp'] else None
    if g is None or p['pos']!='G' and (not s['gp'] or s['points'] is None) or any(p[k] is None for k in ('prior_moves','drafted','team_rate')):return None,'Missing inputs'
    pos=p['pos'];cl=p['cls'];get=lambda i:C[str(i)]
    z=get(8)+g*get(9)+(0 if pos=='G' else s['points']/s['gp'])*get(10)+((s['sv_pct']-.9)*100 if pos=='G' and s['sv_pct'] is not None else 0)*get(11)+(pos=='D')*get(12)+(pos=='G')*get(13)+(cl=='So')*get(14)+(cl=='Jr')*get(15)+(cl=='Sr')*get(16)+(cl=='Gr')*get(17)+p['drafted']*get(18)+(p['prior_moves']>0)*get(19)+(g-p['prior_share'] if p['prior_share'] is not None else 0)*get(20)+p['team_rate']*10*get(21)
    if pos!='G' and s['avg_toi_min'] is not None:z+=(s['avg_toi_min']-get(50 if pos=='D' else 49))/5*get(48)
    prob=1/(1+math.exp(-z));return prob,'Transfer more likely' if prob>=.5 else 'Stay more likely'
def merge(profile,previous,rows,issues):
    ids={p['id']:p for p in profile['players']};old={r['id']:r for r in previous['players']};seen=Counter(str(r.get('id')) for r in rows);new=dict(old);changes=0;accepted=0
    for r in rows:
        pid=str(r.get('id'))
        if seen[pid]!=1:issues.append(f'{pid}: duplicate source rows, skipped');continue
        if pid not in ids:issues.append(f'{pid}: new/unknown player; add to Eligibility before scoring');continue
        try:
            v=validate(r,ids[pid],profile['season']);last=old.get(pid)
            if last and (v['team_gp']<last['team_gp'] or v['gp']<last['gp'] or v['as_of']<last['as_of']):raise ValueError('Older or regressing totals; previous retained')
            comparable=('gp','team_gp','points','goals','assists','sv_pct','avg_toi_min','goalie_minutes')
            if last is None or any(v[k]!=last.get(k) for k in comparable):changes+=1
            new[pid]=v;accepted+=1
        except Exception as e:issues.append(f'{pid}: {e}')
    accepted_ids={pid for pid,v in new.items() if old.get(pid) is not v}
    for pid,v in list(new.items()):
        if pid not in accepted_ids and rows:new[pid]={**v,'freshness':'not refreshed; previous snapshot retained'}
    return {'season':profile['season'],'players':list(new.values())},changes,accepted
def publish(profile,snapshot,stamp,status,issues,accepted,changes,write_history=False):
    sm={r['id']:r for r in snapshot['players']}; out=[]
    for p in profile['players']:
        s=sm.get(p['id'])
        if not s:continue
        pr,decision=score(p,s,profile['model'])
        out.append({**s,**{k:p[k] for k in ('name','pos','cls','eligibility','years_left')},'transfer_pct':pr,'stay_pct':1-pr if pr is not None else None,'outlook':decision})
    out.sort(key=lambda r:(r['transfer_pct'] is None,-(r['transfer_pct'] or 0),r['name']))
    for i,r in enumerate(out,1):r['rank']=i if r['transfer_pct'] is not None else None
    summary={'schema_version':1,'season':profile['season'],'updated_at':stamp,'status':status,'accepted':accepted,'changed_players':changes,'issue_count':len(issues),'scored':sum(r['transfer_pct'] is not None for r in out),'players':out}
    dump(DATA/'latest.json',summary)
    (DATA/'latest.js').write_text('window.HOCKEY_LATEST='+json.dumps(summary,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')+';\n',encoding='utf-8')
    fields=['id','name','school','pos','cls','eligibility','years_left','gp','team_gp','goals','assists','points','sv_pct','avg_toi_min','goalie_minutes','toi_status','as_of','freshness','source','transfer_pct','stay_pct','outlook','rank']
    with (DATA/'latest.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(out)
    dump(DATA/'refresh_report.json',{'updated_at':stamp,'status':status,'accepted':accepted,'changed_players':changes,'issues':issues})
    if write_history and changes:
        with (DATA/'history.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'timestamp':stamp,'players':[[r['id'],r['gp'],r['team_gp'],r['transfer_pct'],r['eligibility']] for r in out]},separators=(',',':'))+'\n')
    return summary
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--local-feed');ap.add_argument('--school');ap.add_argument('--seed-only',action='store_true');args=ap.parse_args()
    profile=read(DATA/'profiles.json');previous=read(DATA/'snapshot.json')
    if args.seed_only:
        report=publish(profile,previous,'2026-12-21','snapshot, not live',[],0,0)
    else:
        rows,issues=collect(args,profile)
        if not rows:raise SystemExit('No valid feed rows; existing published data preserved. '+('; '.join(issues[:3])))
        snapshot,changes,accepted=merge(profile,previous,rows,issues)
        if not accepted:raise SystemExit('No accepted rows; existing published data preserved. '+('; '.join(issues[:3])))
        dump(DATA/'snapshot.json',snapshot)
        report=publish(profile,snapshot,now(),'updated' if not issues else 'partial refresh; see report',issues,accepted,changes,True)
    print(f"{report['status']}: {len(report['players'])} players, {report['scored']} scored, {report['changed_players']} stats changed, {report['issue_count']} issues")
if __name__=='__main__':main()
