# Tommies Hockey | Automatic update kit

**Start here.** This is a working updater package, not a live connection yet. Your existing 2026–27 workbook is unchanged. The website opens with the December 21, 2026 snapshot; all 1,616 player identities and 1,392 eligible-player forecast values are carried over accurately. The 220 exhausted and four review-held players are not scored. No DOBs, verified enrollment fields, or private eligibility evidence are exported to the website.

## 1. Open the website
Unzip the **entire** archive, then double-click `index.html`. Keep the `data` folder alongside it. The Transfer Risk Board reads the shared snapshot; search, filter and sort by eligibility, college, stats, transfer/stay, and ice time. It displays the latest successful update and missing or stale statistics. The website checks its published data every five minutes while open. The manual scenario and historical tabs remain available.

## 2. Enable automatic GitHub updates
1. Create or choose a GitHub repository. A private repository is recommended for private analysis. **Never upload your original workbook or private eligibility evidence to a public repository.** GitHub Pages and public repositories are publicly viewable unless your plan and configuration support access restriction. Confirm rights to publish the data first.
2. Upload this extracted package, preserving the directory structure, including the hidden `.github/workflows/refresh.yml`. GitHub's desktop app or Git CLI makes uploading hidden folders easier. The repository's root should contain `index.html`, `data/`, `scripts/`, `tests/`, `excel/`, and `.github/`.
3. In the repository, go to **Settings → Secrets and variables → Actions → Variables**. Add a repository variable named `DATA_PROVIDER` with value `feed` or `chn` only after you have authorized data access (see below). Without this variable, scheduled refresh is deliberately inactive.
4. If publishing the website is authorized, use **Settings → Pages → Build and deployment → Source: GitHub Actions** and add repository variable `PUBLISH_SITE=true`. Leave it unset for data refresh only. The workflow uploads only the site and shared stats files; it does not deploy private workbook/profile files.
5. Open **Actions → Refresh college hockey stats → Run workflow**. Check the output and `data/refresh_report.json`. If repository restrictions block commits, permit the workflow to write to the default branch or use an authorized PR-based process.
6. The workflow checks every hour at minute 17. GitHub may delay scheduled jobs, and source publication can lag game completion. It is not guaranteed real-time. The website's feed will update after successful refresh/deployment; the last good snapshot remains when the source fails. You can manually run the workflow whenever necessary.

### A. Authorized CSV feed (preferred for live use)
Set `DATA_PROVIDER=feed`. Set repository secret `STATS_FEED_URL` to an authorized HTTPS CSV endpoint; if needed, set `STATS_FEED_TOKEN` to its bearer token. The updater accepts cumulative season statistics rather than game deltas (so reruns never double-count). Required headers:

```csv
player_id,school,season,gp,team_gp,points,goals,assists,sv_pct,avg_toi_min,goalie_minutes,as_of,source
```

- Player ID is the CHN ID in your workbook; provide a mapping if your provider uses a different ID.
- `season` is the fall year, 2026 for 2026–27.
- School spelling must match the workbook. `gp` and `team_gp` must be cumulative.
- Points are required for skaters; goals/assists optional but when both are supplied they must reconcile. Goalies use save percentage and minutes. `sv_pct` accepts .908 or 90.8%. `avg_toi_min` accepts decimal minutes or MM:SS.
- `as_of` is ISO YYYY-MM-DD for this published snapshot. Do not send credentials or signed secret URLs in the source column.
- Missing TOI stays blank and does not generate an ice-time adjustment. Previously known stats for omitted players are retained, clearly marked as not refreshed.
- Local offline test/import: `python scripts/update.py --local-feed path/to/authorized_stats.csv`.

### B. College Hockey News adapter (permission required)
CHN's team overall tables include scoring and goaltending, plus average time on ice. The CHN page attributes TOI tracking to Sportlogiq. Public visibility does not itself establish automated extraction or redistribution rights. Ask for permission or an approved data feed before enabling.
If CHN gives you permission to fetch and use these tables, set `DATA_PROVIDER=chn` and `CHN_ACCESS_ALLOWED=true`. The updater queries one season-specific team table per school (62 teams), pauses between requests, checks the season/header/totals, uses linked CHN IDs where available, then uniquely matched school+name, and refuses suspiciously incomplete tables. Update failures are reported. Do not defeat rate limits or access barriers. Disable the adapter if the provider withdraws access or changes its terms. This adapter is tested against representative HTML, **not live against CHN**.
Source documentation: https://www.collegehockeynews.com/info/?d=stats-glossary  
Example team table: https://www.collegehockeynews.com/stats/team/St-Thomas/63/overall,20262027

## 3. Connect the existing Excel workbook
The package includes an Excel Office Script rather than an altered workbook. If your Microsoft 365 plan and organization support Office Scripts and Power Automate:
1. Save the existing predictor workbook in OneDrive or SharePoint. Open it using Excel for the web.
2. In Excel, go to **Automate → New Script**. Replace the editor content with `excel/sync_latest.ts`, save as “Sync hockey stats.”
3. In Power Automate create a scheduled cloud flow (e.g. hourly, after the GitHub job). Use an HTTP GET action for your authorized published `https://YOUR-SAFE-FEED/data/latest.json` URL, then **Excel Online (Business) → Run script**. Set the file to your workbook, `latestJson` to the response body (converted to a string if needed), `targetPeriod` to Midseason, and `confirmFinal` to false.
4. Run it manually on a COPY first. If the flow cannot access your private feed, use an authorized connector instead of making the data public. HTTP and Office Scripts availability varies by plan (some connectors require a paid license).
5. The script matches the workbook's Player ID column, checks school and season, refuses duplicate/regressing/stale stats, updates only the designated input columns, and asks Excel for full recalculation. All eligibility, model, forecast formulas, custom notes and historical records stay in place.
6. To retain a true midseason snapshot, pause the midseason sync on your chosen cutoff or save a dated workbook copy. At actual season completion, run the same script with targetPeriod **End Season** and confirmFinal **true**. Rows labeled Scenario are preserved. Never treat in-season statistics as final.
7. When eligibility or model weights change, run `excel/export_profiles.ts` in Excel, copy its returned JSON to a file, then run `python scripts/sync_profiles.py workbook-profiles.json` locally and commit the updated `data/profiles.json` and latest output files. The exported profile contains no birthdates/private enrollment or evidence. This is an explicit synchronization step: workbook remains the source of truth for the model and eligibility. New or relocated players require workbook profile and team mapping review before feed matching.

The Excel Office Scripts are supplied for you to install; they have not been run in your Microsoft account. Without Microsoft automation, the hosted website and CSV can still auto-update; the existing downloaded workbook will not refresh itself. You may use `data/latest.csv` as an Excel import or use the script on demand. A local XLSX file cannot run a cloud job while it is closed without a separate integration.

## How the forecast behaves
- The original 2026–27 model coefficients are used. The model predicts transfer vs stay **conditional on returning to Division I**; does not predict portal entry, retirement or pro signing.
- Eligibility estimates are taken from the workbook. No forecasts are produced for exhausted or review-held players.
- Updated averages come from reported cumulative ice time, not averaging old averages. Goalie minutes are divided by goalie GP; unavailable skater TOI is not a zero.
- Changes append compact forecast history to data/history.jsonl; snapshots are cumulative and repeat runs do not add games.
- The updater is pinned to the 2026–27 season. Next academic year, refresh workbook profiles, season and baseline rather than reusing old season totals.
- Data coverage is best-effort and depends on an authorized feed. Neither feed permission, access credentials, GitHub deployment, nor Excel automation have been established here.

## Verification
`python -m unittest discover -s tests -v` runs six source-parser/model/safety checks. Seed parity was independently verified against the existing workbook's predictions. The HTML and linked JavaScript were syntax-checked. Test fixtures are synthetic and do not publish test forecasts. 
