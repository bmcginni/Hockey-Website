/**
 * Excel Online Office Script. Pass the JSON response as latestJson.
 * Does not overwrite eligibility, model, notes or end-season scenarios.
 * Run with Power Automate (HTTP GET data/latest.json -> Run script).
 */
interface HockeyStat {
  id: string; name: string; school: string; season: number;
  gp: number; team_gp: number; points: number | null; sv_pct: number | null;
  avg_toi_min: number | null; goalie_minutes: number | null;
  as_of: string; toi_status: string; freshness: string;
}
interface HockeyFeed {schema_version: number; season: number; updated_at: string; players: HockeyStat[]}
function main(workbook: ExcelScript.Workbook, latestJson: string, targetPeriod: string = "Midseason", confirmFinal: boolean = false): string {
  const feed = JSON.parse(latestJson) as HockeyFeed;
  const model = workbook.getWorksheet("Model");
  if (!feed || feed.schema_version !== 1 || feed.season !== Number(model.getRange("C5").getValue()) || !Array.isArray(feed.players)) {
    throw new Error("Feed schema or season does not match workbook.");
  }
  if (targetPeriod !== "Midseason" && targetPeriod !== "End Season") throw new Error("Choose Midseason or End Season.");
  if (targetPeriod === "End Season" && !confirmFinal) throw new Error("Confirm the season is complete before entering final totals.");
  const mid = workbook.getWorksheet(targetPeriod);
  const table = mid.getTable(targetPeriod === "Midseason" ? "MidseasonTable" : "EndSeasonTable");
  const rows = table.getRangeBetweenHeaderAndTotal();
  const header = table.getHeaderRowRange().getValues()[0].map(v=>String(v));
  const idx = (name: string): number => {
    const i = header.indexOf(name);
    if (i < 0) throw new Error("Missing column: " + name);
    return i;
  };
  const ids = rows.getColumn(idx("Player ID")).getValues();
  const schools = rows.getColumn(idx("School")).getValues();
  const gps = rows.getColumn(idx("Games played")).getValues();
  const tgp = rows.getColumn(idx("Team games")).getValues();
  const dates = rows.getColumn(idx("Stats as of")).getValues();
  const bases = rows.getColumn(idx("Data basis")).getValues();
  const data = new Map<string,HockeyStat>();
  const dup = new Set<string>();
  for (const p of feed.players) { if (data.has(String(p.id))) dup.add(String(p.id)); data.set(String(p.id),p); }
  const fields = ["Games played","Team games","Points (skater)","Save % (goalie)","Avg TOI (min)","Stats as of","Goalie total min","TOI source status"];
  const columns = fields.map(x=>rows.getColumn(idx(x)));
  const matrix = columns.map(c=>c.getValues());
  let updated = 0; let skipped = 0;
  const val = (x: number | null): number | string => x===null || !Number.isFinite(x) ? "" : x;
  for(let i=0;i<ids.length;i++){
    const id=String(ids[i][0]); const r=data.get(id);
    if(targetPeriod==="End Season" && bases[i][0]==="Scenario"){skipped++;continue;}
    if(!r || dup.has(id) || r.school!==String(schools[i][0]) || !Number.isInteger(r.gp) || !Number.isInteger(r.team_gp) || r.gp<0 || r.team_gp<=0 || r.gp>r.team_gp || r.gp<Number(gps[i][0]) || r.team_gp<Number(tgp[i][0])) {skipped++;continue;}
    // Previous or seed-only data cannot overwrite a user's fresher manual stats.
    if(r.freshness!=="verified"){skipped++;continue;}
    const date = Date.parse(r.as_of+"T00:00:00Z")/86400000+25569;
    if(!Number.isFinite(date) || (typeof dates[i][0]==="number" && date<Number(dates[i][0]))){skipped++;continue;}
    if(r.points!==null && (!Number.isInteger(r.points)||r.points<0) || r.sv_pct!==null && (r.sv_pct<0||r.sv_pct>1) || r.avg_toi_min!==null && (r.avg_toi_min<0||r.avg_toi_min>150)){skipped++;continue;}
    const v:(number|string)[]=[r.gp,r.team_gp,val(r.points),val(r.sv_pct),val(r.avg_toi_min),date,val(r.goalie_minutes),r.toi_status];
    for(let c=0;c<columns.length;c++)matrix[c][i][0]=v[c];
    if(targetPeriod==="End Season")bases[i][0]="Final stats";
    updated++;
  }
  if(updated>0){
    for(let c=0;c<columns.length;c++)columns[c].setValues(matrix[c]);
    if(targetPeriod==="End Season")rows.getColumn(idx("Data basis")).setValues(bases);
    workbook.getApplication().calculate(ExcelScript.CalculationType.full);
  }
  return "Synced "+updated+" player rows; skipped "+skipped+". Eligibility and formulas preserved.";
}
