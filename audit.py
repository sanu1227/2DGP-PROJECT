"""현재 브랜치의 개발 활동을 오프라인 HTML로 저장한다."""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
import subprocess
import tempfile
import webbrowser


KST = timezone(timedelta(hours=9))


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
        parts.append(f'<path d="M34 {y} H{width-3}" stroke="#c9d5cc"/>'
                     f'<text x="29" y="{y+4}" text-anchor="end">{tick}</text>')
    for index, day in enumerate(days):
        n = counts[day]
        x = 37 + pitch * index
        h = height * n / ceiling
        y = baseline - h
        parts.append(f'<g><title>{day} · {n}회</title><rect x="{x}" y="{y}" '
                     f'width="25" height="{h}" fill="#176b5e"/>'
                     f'<text x="{x+12.5}" y="{y-5}" text-anchor="middle">{n}</text>'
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
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Git 개발 활동 보고서</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f7f5ed;color:#192f30;font:16px/1.45 'Malgun Gothic',sans-serif}}
main{{max-width:1400px;margin:auto;padding:3vw}}header,.chart-title{{display:flex;align-items:center;justify-content:space-between;gap:1em}}
h1,h2,dl,dd,p{{margin:0}}h1{{font-size:clamp(30px,4vw,50px)}}h2{{font-size:22px}}p,small{{color:#49615c}}
button{{font:inherit;padding:.55em 1em;cursor:pointer}}.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;
border-block:1px solid #aebfb4;margin:24px 0;padding:18px 0}}dt{{color:#49615c}}dd{{font-size:clamp(17px,2.1vw,29px);font-weight:bold}}
.content{{display:grid;grid-template-columns:minmax(0,2.6fr) minmax(260px,1fr);gap:32px}}
.summary div{{padding:9px 0;border-bottom:1px solid #d8ded5}}.summary dd{{font-size:21px}}
.scroll{{overflow:auto}}svg{{display:block;width:100%;min-width:640px;font:12px 'Malgun Gothic',sans-serif;fill:#203b36}}
details,footer{{margin-top:18px}}summary{{cursor:pointer}}td,th{{padding:3px 20px;text-align:left}}
@media(max-width:800px){{.metrics{{grid-template-columns:1fr 1fr}}.content{{grid-template-columns:1fr}}}}
@media print{{@page{{size:A4 landscape;margin:12mm}}main{{padding:0}}button,details{{display:none}}.metrics{{grid-template-columns:repeat(4,1fr)}}.content{{grid-template-columns:2.55fr 1fr}}.scroll{{overflow:visible}}svg{{min-width:0}}body{{background:white;print-color-adjust:exact}}}}
</style><main><header><div><h1>Git 개발 활동 보고서</h1><p>{project} · {branch} 브랜치 · {revision[:7]}</p></div>
<button onclick="window.print()">PDF / 인쇄</button></header>
<dl class="metrics"><div><dt>첫 커밋</dt><dd>{first}</dd></div><div><dt>보고서 기준일</dt><dd>{as_of}</dd></div>
<div><dt>관찰 기간</dt><dd>{len(days)}일</dd></div><div><dt>전체 커밋</dt><dd>{total}회</dd></div></dl>
<div class="content"><section><div class="chart-title"><h2>일별 커밋 추이</h2><small>0회 날짜 포함</small></div>
<div class="scroll">{daily_chart(days, counts)}</div><p>{first} ~ {as_of} · 가로축은 날짜, 세로축은 커밋 수입니다.</p>
<details><summary>날짜별 수치 보기</summary><table><thead><tr><th>날짜</th><th>커밋 수</th></tr></thead><tbody>{rows}</tbody></table></details>
</section><section><h2>활동 요약</h2><dl class="summary">
<div><dt>가장 활발한 날</dt><dd>{peaks} · {peak}회</dd></div>
<div><dt>활동일</dt><dd>{active}일 ({active/len(days):.1%})</dd><small>전체 관찰 기간 대비</small></div>
<div><dt>하루 평균 / 활동일 평균</dt><dd>{total/len(days):.2f}회 / {total/active:.2f}회</dd><small>각각 전체 {len(days)}일, 커밋한 {active}일 기준</small></div>
<div><dt>시각 이상 신호</dt><dd>{signals}건</dd><small>검사 시점보다 늦은 작성 시각 또는 작성·반영 시각이 24시간 이상 차이 나는 커밋입니다.
이 신호만으로 조작 여부를 판단할 수 없습니다.</small></div></dl></section></div>
<footer><small>표시한 커밋에서 도달 가능한 이력을 검사했습니다. 일별 통계는 기준일까지의 한국 시간 작성일로 집계하고, 관찰 기간은 양 끝 날짜를 포함합니다.</small></footer></main></html>"""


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
