import unittest,sys,json,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update as u
FIXTURE=json.loads((Path(__file__).with_name('fixture.json')).read_text())
PROFILE=FIXTURE['profile']
SEED=FIXTURE['snapshot']
P={x['id']:x for x in PROFILE['players']}; S={x['id']:x for x in SEED['players']}
class TestUpdater(unittest.TestCase):
 def test_seed(self):
  scores=[u.score(P[s['id']],s,PROFILE['model'])[0] for s in SEED['players']]
  self.assertEqual(len(scores),3);self.assertEqual(sum(x is not None for x in scores),2)
  self.assertAlmostEqual(u.score(P['60306'],S['60306'],PROFILE['model'])[0],.6496944422307088)
  for pid,p in P.items():
   if p['eligibility'] not in ('Eligible','Estimated eligible'):self.assertIsNone(u.score(p,S[pid],PROFILE['model'])[0])
 def test_change_and_suppress(self):
  r=copy.deepcopy(S['60306']);r.update(gp=5,team_gp=19,sv_pct=.920,goalie_minutes=260,avg_toi_min=52,as_of='2026-12-22')
  issues=[];m,changes,n=u.merge(PROFILE,SEED,[r],issues)
  self.assertEqual((changes,n,issues),(1,1,[]))
  v=next(x for x in m['players'] if x['id']=='60306')
  self.assertEqual(v['avg_toi_min'],52);self.assertNotEqual(u.score(P['60306'],v,PROFILE['model'])[0],u.score(P['60306'],S['60306'],PROFILE['model'])[0])
  exhausted={**P['60306'],'eligibility':'Estimated exhausted','years_left':0}
  self.assertIsNone(u.score(exhausted,v,PROFILE['model'])[0])
 def test_duplicates_and_regression(self):
  r={**S['60306'],'as_of':'2026-12-22'};issues=[]
  _,_,n=u.merge(PROFILE,SEED,[r,r],issues);self.assertEqual(n,0)
  issues=[];r['gp']=1
  _,_,n=u.merge(PROFILE,SEED,[r],issues);self.assertEqual(n,0)
 def test_missing_toi(self):
  p=next(p for p in P.values() if p['pos']!='G')
  s={**S[p['id']],'avg_toi_min':'0:00','as_of':'2026-12-22'}
  v=u.validate(s,p,2026);self.assertIsNone(v['avg_toi_min'])
  self.assertTrue('unavailable' in v['toi_status'])
 def test_team_parser(self):
  ps=[{'id':'111','name':'Test Skater','school':'Test','pos':'F'},{'id':'222','name':'Test Goalie','school':'Test','pos':'G'}]
  page="""<h2>2026-27 Overall</h2><table><tr><th>Name, Yr</th><th>GP</th><th>G</th><th>A</th><th>Pts.</th><th>TOI/G</th></tr><tr><td><a href='/players/career/Test-Skater/111'>Test Skater</a>, F, Fr</td><td>11</td><td>4</td><td>6</td><td>10</td><td>19:30</td></tr><tr><td>TOTAL</td><td>12</td><td>4</td><td>6</td><td>10</td><td></td></tr></table><table><tr><th>Name, Yr</th><th>GP</th><th>MIN</th><th>SV</th><th>SV%</th></tr><tr><td><a href='/players/career/Test-Goalie/222'>Test Goalie</a>, Fr</td><td>9</td><td>500</td><td>240</td><td>.910</td></tr><tr><td>TOTALS</td><td>12</td><td>720</td><td>330</td><td>.900</td></tr></table>"""
  rs,err=u.parse_team(page,'Test',ps,2026,'Authorized fixture','2026-12-22');self.assertEqual(err,[])
  self.assertEqual(len(rs),2);self.assertEqual(rs[0]['avg_toi_min'],19.5);self.assertEqual(rs[1]['sv_pct'],.91);self.assertAlmostEqual(rs[1]['avg_toi_min'],500/9)
  with self.assertRaises(ValueError):u.parse_team(page.replace('2026-27','2025-26'),'Test',ps,2026,'test','2026-12-22')
 def test_percent_and_toi(self):
  self.assertAlmostEqual(u.minutes('18:15'),18.25);self.assertAlmostEqual(u.sv('91.2%'),.912)
if __name__=='__main__':unittest.main()
