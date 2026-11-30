"""현재 브랜치의 개발 활동을 오프라인 HTML로 저장한다."""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
import subprocess
import webbrowser


KST = timezone(timedelta(hours=9))


def git(*arguments):
    return subprocess.check_output(["git", *arguments], encoding="utf-8").strip()


def report(as_of):
    revision = git("rev-parse", "HEAD")
    dates = [datetime.fromtimestamp(int(timestamp), KST).date()
             for timestamp in git("log", revision, "--format=%at").splitlines()]
    counts = Counter(day for day in dates if day <= as_of)
    if not counts:
        raise ValueError("기준일까지 집계할 커밋이 없습니다.")
    first = min(counts)
    days = [first + timedelta(days=i) for i in range((as_of - first).days + 1)]
    peak = max(counts.values())
    branch = escape(git("branch", "--show-current") or "HEAD")
    bars = []
    for day in days:
        n = counts[day]
        bars.append(f'<div class="col" title="{day} · {n}회"><b>{n}</b>'
                    f'<i style="height:{165*n/peak:.2f}px"></i><small>{day.day}</small></div>')
    rows = "".join(f"<tr><td>{day}</td><td>{counts[day]}</td></tr>" for day in days)
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Git 개발 활동 보고서</title>
<style>
*{{box-sizing:border-box}}body{{background:#f6f4ed;color:#192b2c;font:17px/1.55 'Malgun Gothic',sans-serif;margin:0}}
main{{margin:auto;max-width:1180px;padding:5vw 4vw}}h1{{font-size:clamp(30px,5vw,56px);margin:0}}
h2{{font-size:24px;margin-top:36px}}p{{color:#415a58}}dl{{display:flex;gap:5vw;flex-wrap:wrap;border-block:1px solid #acb6ae;padding:22px 0}}
dd{{margin:4px 0 0;font-size:clamp(22px,2.5vw,34px);font-weight:bold}}
.scroll{{overflow:auto}}.chart{{display:flex;align-items:end;gap:3px;min-width:max-content}}
.col{{min-width:24px;flex:1;text-align:center;display:flex;align-items:center;flex-direction:column;justify-content:end}}
.col i{{background:#25796e;width:65%;display:block}}small{{border-top:1px solid #859e96;width:100%}}
.col b,small{{font-size:12px}}td,th{{padding:3px 22px;border-bottom:1px solid #ccd5cd;text-align:left}}
summary{{cursor:pointer}}@media print{{main{{padding:0}}.col i{{print-color-adjust:exact}}}}
</style><main><h1>Git 개발 활동 보고서</h1><p>용사가 지나간 자리 · {branch} · {revision[:7]}</p>
<dl><div><dt>첫 커밋</dt><dd>{first}</dd></div><div><dt>보고서 기준일</dt><dd>{as_of}</dd></div>
<div><dt>개발 기간</dt><dd>{len(days)}일</dd></div><div><dt>총 커밋</dt><dd>{sum(counts.values())}회</dd></div></dl>
<h2>일별 커밋 수</h2><p>{first:%Y.%m.%d} ~ {as_of:%Y.%m.%d} · 가로축은 날짜, 세로축은 커밋 수</p>
<div class="scroll"><div class="chart">{''.join(bars)}</div></div>
<p>커밋이 있었던 날은 {len(counts)}일입니다. 일일 최다는 {peak}회입니다.</p>
<details><summary>날짜별 수치 보기</summary><table><thead><tr><th>날짜</th><th>커밋 수</th></tr></thead>
<tbody>{rows}</tbody></table></details><p>표시한 커밋에서 도달 가능한 이력을 한국 시간 작성일로 집계했습니다.
개발 기간은 시작일과 기준일을 모두 포함합니다.</p></main></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(KST).date())
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    output = Path(git("rev-parse", "--show-toplevel")) / "git-audit-report.html"
    output.write_text(report(args.as_of), encoding="utf-8")
    print(output)
    if not args.no_open:
        webbrowser.open(output.as_uri())
