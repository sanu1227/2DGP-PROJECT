"""현재 브랜치의 개발 활동을 오프라인 HTML로 저장한다."""

import argparse
import base64
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
import subprocess
import tempfile
import webbrowser


KST = timezone(timedelta(hours=9))


REPORT_STYLE = """
:root {
  color-scheme: light;
  --paper: #fffdf7;
  --ink: #27263b;
  --muted: #655f70;
  --violet: #61558a;
  --amber: #aa551d;
  --rule: #ded9d7;
  --numbers: "Segoe UI", "Malgun Gothic", sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: clamp(16px, 3.4vw, 58px);
  background: radial-gradient(ellipse at 20% 0%, #f0edf1, transparent 62%), #dcd9df;
  font: 15px/1.5 "Malgun Gothic", "Apple SD Gothic Neo", sans-serif;
  color: var(--ink); word-break: keep-all;
}
h1,h2,p,dl,dd,figure { margin: 0; }
button,summary { cursor: pointer; font: inherit; }
button:focus-visible,summary:focus-visible,.scroll:focus-visible {
  outline: 3px solid #b5612a; outline-offset: 4px;
}
.book {
  display: grid; grid-template-columns: minmax(265px,.88fr) minmax(0,2fr);
  max-width: 1390px; margin: 0 auto; align-items: stretch;
  box-shadow: 0 20px 50px -20px #251e3b60, 0 2px 5px #25213020;
}
.cover {
  position: relative; min-width: 0; overflow: hidden; color: #fff9e9;
  display: flex; flex-direction: column; background: #312b49;
  border-radius: 4px 0 0 4px;
}
.cover::after {
  content: ""; pointer-events: none; position: absolute; inset: 0 auto 0 0; width: 12px;
  background: linear-gradient(90deg,#1b172b99,#51475e55 75%,#170e274f);
}
.cover-head { padding: 35px clamp(23px,2.65vw,44px) 0; }
.cover-kind { color: #edcf96; font-size: 14px; font-weight: 700; letter-spacing: .035em; }
h1 { margin: 21px 0 25px; font: 700 clamp(42px,3.9vw,66px)/1.12 Batang, "AppleMyungjo", Georgia, serif; letter-spacing: -.075em; }
h1 span { display: block; }
.art {
  display: block; width: 100%; flex: 1 0 240px; min-height: 250px;
  background-image: linear-gradient(to bottom,#312b49 0%,transparent 13%,transparent 88%,#312b49 100%),var(--art);
  background-size: cover; background-position: 43% 54%;
}
.cover-foot { padding: 17px clamp(23px,2.65vw,44px) 28px; }
.cover-foot dl { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.cover-foot dt { font-size: 12px; color: #dbcced; }
.cover-foot dd { margin-top: 3px; font: 600 17px var(--numbers); font-variant-numeric: tabular-nums; }
.repo { margin-top: 18px; padding-top: 13px; border-top: 1px solid #81759280; font: 12px/1.55 var(--numbers); color: #ece3f0; overflow-wrap: anywhere; }
.page {
  min-width: 0; background: linear-gradient(90deg,#e9e3dc 0,#fbf8f1 7px,var(--paper) 20px);
  padding: clamp(23px,2.9vw,47px); border-radius: 0 4px 4px 0;
}
.page-head,.chart-head,.legend,.foot,.totals,.highlights { display: flex; align-items: center; }
.page-head,.chart-head,.foot { justify-content: space-between; gap: 12px; }
.page-head { border-bottom: 2px solid var(--ink); padding-bottom: 13px; }
.page-head h2 { font-size: clamp(22px,2vw,30px); line-height: 1.2; letter-spacing: -.065em; }
.print {
  padding: 5px 12px; background: transparent; border: 1px solid #c1b9c7; color: var(--ink);
  font-weight: 650; font-size: 12px; border-radius: 4px;
}
.print:hover { background: #eee9f2; }
.totals { padding: 23px 0 24px; justify-content: space-between; gap: 15px; align-items: end; }
.totals dt,.highlights dt { color: var(--muted); font-size: 13px; font-weight: 600; }
.totals dd,.highlights dd { font-family: var(--numbers); font-variant-numeric: tabular-nums; }
.total dd { font-size: clamp(54px,5.8vw,92px); line-height: 1; letter-spacing: -.07em; font-weight: 680; }
.unit { font: 600 .36em "Malgun Gothic",sans-serif; margin-left: .22em; letter-spacing: 0; }
.means { display: flex; gap: clamp(16px,2.3vw,43px); padding: 0 0 2px clamp(14px,2.2vw,34px); border-left: 1px solid var(--rule); }
.means dd { font-size: clamp(26px,2.5vw,40px); font-weight: 650; line-height: 1.24; color: #514b77; letter-spacing: -.055em; }
.means .unit { font-size: .47em; }.means small { display: block; font: 12px/1.5 "Malgun Gothic", sans-serif; letter-spacing: 0; color: var(--muted); }
.chart { padding: 17px 0 12px; border-block: 1px solid var(--rule); }
.chart h2 { font-size: 19px; letter-spacing: -.045em; }
.legend { gap: 12px; color: var(--muted); font-size: 12px; }
.legend span { display: inline-flex; align-items: center; gap: 5px; }
.legend i { display: inline-block; width: 14px; height: 0; border-top: 2px dashed var(--violet); }
.legend b { width: 8px; height: 8px; background: var(--amber); }
.scroll { overflow: auto; margin: 12px 0 2px; scrollbar-color: #c3b8cd transparent; }
svg { display: block; width: 100%; min-width: 570px; font: 13px var(--numbers); fill: var(--muted); font-variant-numeric: tabular-nums; }
.grid { stroke: #e1dcdb; }.avg-line { stroke: #71658c; stroke-width: 1.5; stroke-dasharray: 5 4; }
.bar { fill: var(--violet); }.peak .bar { fill: var(--amber); }
.count { paint-order: stroke; stroke: var(--paper); stroke-width: 2.5px; font-weight: 600; fill: #393346; }.peak .count { fill: #8d421a; font-weight: 750; }
.axis { font-size: 11px; color: var(--muted); }
.scroll-hint { display: none; }
.highlights { justify-content: space-between; align-items: start; padding: 19px 0 15px; gap: 13px; }
.highlights dd { font-size: clamp(17px,1.5vw,24px); font-weight: 650; letter-spacing: -.04em; }
.highlights small { white-space: nowrap; font-size: 13px; font-weight: 500; color: var(--muted); }
.note,.foot { color: var(--muted); font-size: 12px; }
.note { max-width: 75ch; }
.foot { border-top: 1px solid var(--rule); margin-top: 16px; padding-top: 12px; align-items: baseline; }
.foot p { max-width: 44ch; }
details { margin-top: 13px; }summary { color: #514574; font-size: 13px; font-weight: 700; width: fit-content; }
.table-scroll { max-height: 260px; overflow: auto; margin-top: 8px; }
thead { position: sticky; top: 0; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th,td { border-bottom: 1px solid var(--rule); padding: 6px 10px; text-align: right; }
th:first-child,td:first-child { text-align: left; }th { background: #f0ebf1; }
@media(max-width:990px) and (min-width:761px){
  body{padding:20px 14px}.book{grid-template-columns: minmax(218px,.7fr) minmax(0,2fr)}
  .cover-head,.cover-foot{padding-inline:21px}.page{padding:24px 20px}.means{gap:13px}.cover-foot dl{grid-template-columns:1fr}
  .highlights{flex-wrap:wrap}.scroll svg{min-width:515px}
}
@media(max-width:760px){
  body{padding:12px}.book{display:block}.cover{display:grid;grid-template-columns:1.18fr 1fr;border-radius:4px 4px 0 0}
  .cover-head{padding:24px 0 0 24px}.cover-kind{font-size:12px}
  h1{font-size:clamp(36px,6vw,47px);margin:12px 0}
  .art{grid-column:2;grid-row:1 / 3;min-height:0;background-image:linear-gradient(90deg,#312b49,transparent 25%),var(--art);background-position:42% center}
  .cover-foot{padding:5px 0 18px 24px}.cover-foot dl{gap:5px;grid-template-columns:1fr}.cover-foot dl>div{display:flex;align-items:baseline;gap:6px}.cover-foot dt{font-size:10px}.cover-foot dd{font-size:12px}.repo{font-size:10px;margin-top:8px;padding-top:6px}
  .page{padding:22px 18px;background:var(--paper)}.totals{gap:6px;padding-block:17px}
  .means{gap:12px;padding-left:13px}.means dd{font-size:23px}.means small,.totals dt,.highlights dt{font-size:11px}
  .total dd{font-size:49px}.highlights{display:grid;grid-template-columns:1fr 1fr}.highlights dd{font-size:18px}
  .chart-head{flex-wrap:wrap}.legend{font-size:11px}.scroll-hint{display:inline}.foot{display:block}.note{font-size:11px}
}
@media print{
  @page{size:A4 landscape;margin:8mm}*{print-color-adjust:exact}body{padding:0;background:white;font-size:12px}
  .book{display:grid;grid-template-columns:29% minmax(0,1fr);box-shadow:none;max-width:none;min-height:174mm;break-inside:avoid}
  .cover{display:flex;border-radius:0}.cover-head{padding:24px 22px 0}.cover-kind{font-size:13px}h1{font-size:41px;margin:15px 0}
  .art{min-height:180px;flex:1;background-image:linear-gradient(to bottom,#312b49,transparent 14%,transparent 88%,#312b49),var(--art)}
  .cover-foot{padding:14px 20px 20px}.cover-foot dl{display:grid;grid-template-columns:1fr 1fr;gap:8px}.cover-foot dl>div{display:block}.cover-foot dd{font-size:14px}
  .repo{font-size:10px}.page{padding:22px 25px}.totals{padding:15px 0}.total dd{font-size:62px}.means dd{font-size:27px}
  .chart{padding:12px 0}.scroll{overflow:visible}.scroll svg{min-width:0}.scroll-hint,.print,details{display:none}
  .highlights{display:flex;padding:14px 0 8px}.highlights dd{font-size:17px}.note,.foot{font-size:10px}
  .foot{margin-top:11px;padding-top:8px}
}
"""


def git(*arguments):
    return subprocess.check_output(["git", *arguments], encoding="utf-8").strip()


def daily_chart(days, counts):
    """날짜 순서와 0회 날짜를 보존한 인쇄 가능한 막대그래프."""
    peak = max(counts.values())
    step = max(1, (peak + 7) // 8)
    ceiling = ((peak + step - 1) // step) * step
    height, baseline, pitch = 190, 218, 29
    width = 46 + pitch * len(days)
    parts = [f'<svg role="img" aria-label="일별 커밋 수" viewBox="0 0 {width} 249">']
    for tick in range(0, ceiling + 1, step):
        y = baseline - height * tick / ceiling
        parts.append(f'<path d="M34 {y} H{width-3}" class="grid"/>'
                     f'<text x="29" y="{y+4}" text-anchor="end">{tick}</text>')
    average = sum(counts.values()) / len(days)
    average_y = baseline - height * average / ceiling
    parts.append(f'<path class="avg-line" d="M34 {average_y:.2f} H{width-3}"><title>'
                 f'하루 평균 {average:.2f}회</title></path>')
    for index, day in enumerate(days):
        n = counts[day]
        x = 37 + pitch * index
        h = height * n / ceiling
        y = baseline - h
        emphasis = ' class="peak"' if n == peak else ""
        parts.append(f'<g{emphasis}><title>{day} · {n}회</title><rect class="bar" x="{x}" y="{y}" '
                     f'width="25" height="{h}" rx="1.3"/>'
                     f'<text class="count" x="{x+12.5}" y="{y-5}" text-anchor="middle">{n}</text>'
                     f'<text x="{x+12.5}" y="{baseline+18}" text-anchor="middle">{day.day}</text></g>')
    return "".join(parts) + "</svg>"


def report(as_of, revision="HEAD"):
    revision = git("rev-parse", "--verify", revision + "^{commit}")
    now = datetime.now(KST)
    counts = Counter()
    signals = 0
    for pair in git("log", revision, "--format=%at %ct").splitlines():
        author, committer = map(int, pair.split())
        stamp = datetime.fromtimestamp(author, KST)
        if stamp.date() <= as_of:
            counts[stamp.date()] += 1
        if stamp > now or abs(author - committer) >= 24 * 3600:
            signals += 1
    if not counts:
        raise ValueError("기준일까지 집계할 커밋이 없습니다.")
    first = min(counts)
    days = [first + timedelta(days=i) for i in range((as_of - first).days + 1)]
    total, active = sum(counts.values()), len(counts)
    peak = max(counts.values())
    peaks = ", ".join(str(day) for day in sorted(counts) if counts[day] == peak)
    branch = escape(git("branch", "--show-current") or "HEAD")
    project = escape(Path(git("rev-parse", "--show-toplevel")).name)
    rows = "".join(f"<tr><td>{day}</td><td>{counts[day]}</td></tr>" for day in days)
    cover = Path(__file__).resolve().parent / "docs/3차발표/보고서-표지.webp"
    art_style = ""
    if cover.is_file():
        encoded = base64.b64encode(cover.read_bytes()).decode("ascii")
        art_style = f"--art:url('data:image/webp;base64,{encoded}')"
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Git 개발 활동 보고서 · {project}</title>
<style>{REPORT_STYLE}</style></head><body>
<main class="book">
  <header class="cover" style="{art_style}">
    <div class="cover-head"><p class="cover-kind">Git 개발 활동 보고서</p><h1><span>용사가</span><span>지나간 자리</span></h1></div>
    <div class="art" aria-hidden="true"></div>
    <div class="cover-foot">
      <dl><div><dt>첫 커밋</dt><dd>{first}</dd></div><div><dt>보고서 기준일</dt><dd>{as_of}</dd></div></dl>
      <p class="repo">{project}<br>{branch} 브랜치 · {revision[:7]}</p>
    </div>
  </header>
  <article class="page">
    <div class="page-head"><h2>개발 활동</h2><button class="print" onclick="window.print()">PDF / 인쇄</button></div>
    <div class="totals">
      <dl class="total"><dt>전체 커밋</dt><dd>{total}<span class="unit">회</span></dd></dl>
      <dl class="means">
        <div><dt>하루 평균</dt><dd>{total/len(days):.2f}<span class="unit">회</span><small>전체 {len(days)}일 기준</small></dd></div>
        <div><dt>활동일 평균</dt><dd>{total/active:.2f}<span class="unit">회</span><small>커밋한 {active}일 기준</small></dd></div>
      </dl>
    </div>
    <section class="chart">
      <div class="chart-head"><h2>일별 커밋 추이</h2><div class="legend"><span><i aria-hidden="true"></i>하루 평균</span><span><b aria-hidden="true"></b>최다 커밋일</span></div></div>
      <div class="scroll" tabindex="0" role="region" aria-label="일별 커밋 그래프">{daily_chart(days, counts)}</div>
      <div class="axis">날짜별 커밋 수 (회) · 0회 날짜 포함<span class="scroll-hint"> · 좌우로 보기</span></div>
    </section>
    <dl class="highlights" aria-label="활동 요약">
      <div><dt>가장 활발한 날</dt><dd>{peaks} <small>· {peak}회</small></dd></div>
      <div><dt>활동일 / 관찰 기간</dt><dd>{active}일 / {len(days)}일 <small>({active/len(days):.1%})</small></dd></div>
      <div><dt>시각 이상 신호</dt><dd>{signals}건</dd></div>
    </dl>
    <p class="note">시각 이상 신호는 미래에 작성됐거나 작성·반영 시각이 24시간 이상 차이 나는 커밋을 셉니다. 신호만으로 조작 여부를 판단할 수 없습니다.</p>
    <footer class="foot">한국 시간 작성일 기준. 관찰 기간은 첫 커밋일과 보고서 기준일을 포함합니다.</footer>
    <details><summary>날짜별 수치 보기</summary><div class="table-scroll" tabindex="0" aria-label="커밋 상세 내역" role="region"><table><thead><tr><th scope="col">날짜</th><th scope="col">커밋 수</th></tr></thead><tbody>{rows}</tbody></table></div></details>
  </article>
</main></body></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(KST).date())
    parser.add_argument("--revision", default="HEAD", help="집계할 커밋 (기본값 HEAD)")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    try:
        output = Path(git("rev-parse", "--show-toplevel")) / "git-audit-report.html"
    except subprocess.CalledProcessError:
        message = "Git 저장소를 찾지 못했습니다. 프로젝트 저장소 폴더에서 PowerShell을 열고 python audit.py를 실행하세요."
        if not args.no_open:
            with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as help_file:
                help_file.write(f'<!doctype html><meta charset="utf-8"><title>저장소 위치 확인</title><p>{message}</p>')
            webbrowser.open(Path(help_file.name).as_uri())
        parser.exit(1, message)
    output.write_text(report(args.as_of, args.revision), encoding="utf-8")
    print(output)
    if not args.no_open:
        webbrowser.open(output.as_uri())
