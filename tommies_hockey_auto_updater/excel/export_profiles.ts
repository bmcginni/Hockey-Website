/** Run after changes to workbook eligibility or model coefficients. Returns JSON.
 *  Save result locally as workbook-profiles.json then run the profile sync tool. */
function main(workbook: ExcelScript.Workbook): string {
 const t=workbook.getWorksheet("Eligibility").getTable("EligibilityTable");
 const cols=t.getHeaderRowRange().getValues()[0].map(v=>String(v)); const rows=t.getRangeBetweenHeaderAndTotal().getValues();
 const keys=["Player ID","Player","School","Pos","Class","Eligibility status","Years left after 2026-27","Prior same-school GP share","Prior D-I moves","Drafted pre-year (1/0)","Prior school transfer share","Prior avg TOI (min)"];
 const idx=keys.map(k=>cols.indexOf(k)); if(idx.some(i=>i<0))throw new Error("Unsupported workbook layout.");
 const n=(v:string|number|boolean):number|null=>typeof v==="number"?v:null;
 const players=rows.filter(r=>String(r[idx[1]]).trim()!=="").map(r=>({id:String(r[idx[0]]),name:String(r[idx[1]]),school:String(r[idx[2]]),pos:String(r[idx[3]]),cls:String(r[idx[4]]),eligibility:String(r[idx[5]]),years_left:n(r[idx[6]]),prior_share:n(r[idx[7]]),prior_moves:n(r[idx[8]]),drafted:n(r[idx[9]]),team_rate:n(r[idx[10]]),prior_toi:n(r[idx[11]])}));
 const m=workbook.getWorksheet("Model");const model:{[key:string]:number}={};for(const i of [8,9,10,11,12,13,14,15,16,17,18,19,20,21,48,49,50])model[String(i)]=Number(m.getRange("C"+i).getValue());
 return JSON.stringify({season:Number(m.getRange("C5").getValue()),players,model});
}
