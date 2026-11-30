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
:root{color-scheme:light;--ink:#172e36;--soft:#506773;--mist:#eaf1f3;--line:#d8e3e6;--jade:#166e73;--gold:#a35714}
*{box-sizing:border-box}
body{margin:0;background:#edf2f3;color:var(--ink);font:15px/1.55 "Malgun Gothic","Apple SD Gothic Neo",sans-serif;word-break:keep-all}
h1,h2,p,dl,dd{margin:0}button,summary{font:inherit;cursor:pointer}
:focus-visible{outline:3px solid #d28d36;outline-offset:3px}
main{width:min(1280px,100%);margin:auto;padding:28px clamp(14px,3vw,46px) 18px}
.cover{overflow:hidden;border-radius:18px;background:#102c36;color:#f8f9f6;box-shadow:0 8px 24px #12313a12}
.hero{isolation:isolate;position:relative;padding:26px clamp(24px,3vw,44px) 32px;min-height:222px;display:flex;flex-direction:column;justify-content:center;gap:9px}
.hero:before,.hero:after{content:"";position:absolute;inset:0;z-index:-1}
.hero:before{background-image:var(--art);background-size:auto 121%;background-repeat:no-repeat;background-position:right 60%}
.hero:after{background:linear-gradient(90deg,#102831 4%,#102831 26%,#102831ea 39%,#10283192 54%,#10283105 79%)}
.game{font-weight:700;color:#ffcc8a;font-size:16px}
h1{font-size:clamp(35px,4.1vw,60px);line-height:1.14;letter-spacing:-.065em}
.repo{font-size:13px;color:#d8e8e9;display:flex;align-items:center;flex-wrap:wrap;gap:9px}
.repo span+span{border-left:1px solid #90a8a580;padding-left:9px}
.print{position:absolute;z-index:1;top:16px;right:18px;padding:6px 12px;background:#112e38ed;color:#fff;border:1px solid #bbd0cb77;border-radius:6px;font-size:13px}
.print:hover{background:#2e5058}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:#183540;padding:18px 0 21px}
.metrics div{padding-inline:clamp(18px,2.7vw,42px)}
.metrics div+div{border-left:1px solid #47616a}
.metrics dt{font-size:13px;color:#c5d8dc;margin-bottom:2px}
.metrics dd{font-family:"Segoe UI","Malgun Gothic",sans-serif;font-size:clamp(22px,2.15vw,32px);font-weight:650;line-height:1.3;letter-spacing:-.04em;font-variant-numeric:tabular-nums;white-space:nowrap}
.metrics .unit{font:600 .6em "Malgun Gothic",sans-serif;padding-left:.25em}
.content{display:grid;grid-template-columns:minmax(0,2.32fr) minmax(280px,1fr);gap:18px;margin-top:18px;align-items:start}
.panel{min-width:0;border:1px solid #d6e0e2;border-radius:14px;background:white;padding:clamp(17px,2.1vw,29px)}
h2{font-size:22px;letter-spacing:-.055em;line-height:1.25}
.chart-head{display:flex;align-items:start;justify-content:space-between;gap:12px}.chart-head p,.sub,.note,footer{color:var(--soft);font-size:12px}
.chart-head p{margin-top:5px}.legend{font-size:12px;color:#79511c;white-space:nowrap;padding-top:5px}.legend:before{content:"";width:9px;height:9px;display:inline-block;background:var(--gold);margin-right:5px;border-radius:2px}
.scroll{overflow:auto;margin:19px 0 6px}svg{width:100%;min-width:570px;display:block;font:12px "Segoe UI","Malgun Gothic",sans-serif;fill:#405e68;font-variant-numeric:tabular-nums}
svg path{stroke:#dbe6e7;stroke-dasharray:2 3}svg rect{fill:var(--jade)}svg .peak rect{fill:var(--gold)}svg .peak .count{fill:#85440e;font-weight:700}svg .count{fill:var(--ink);font-weight:600}
.scroll-hint{display:none}.axis{display:flex;align-items:center;justify-content:space-between;color:var(--soft);font-size:12px}
details{border-top:1px solid var(--line);margin-top:17px;padding-top:12px}summary{color:var(--jade);font-size:14px;font-weight:700}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;margin-top:10px}th,td{padding:5px 12px;border-bottom:1px solid var(--line);text-align:right}th:first-child,td:first-child{text-align:left}thead{background:#eef5f5}
.summary{margin-top:12px}.entry{padding:9px 0;border-bottom:1px solid var(--line)}.entry:last-child{border:0;padding-bottom:0}
.entry dt,.means dt{font-size:13px;color:var(--soft)}.entry dd{font-size:19px;font-weight:700;letter-spacing:-.045em}.entry dd span{font-size:15px;color:var(--soft)}
.means{display:grid;grid-template-columns:1fr 1fr;gap:8px;background:#e9f4f3;border-radius:9px;margin:12px 0 2px;padding:12px 14px}
.means strong{display:block;font:700 25px/1.3 "Segoe UI","Malgun Gothic",sans-serif;color:#145f65;letter-spacing:-.045em}.means small{font-size:12px;color:var(--soft)}
.note{margin-top:5px;line-height:1.55}.inline{display:flex;align-items:baseline;justify-content:space-between;gap:8px}.entry .signal{font-size:17px;color:#275a56}
footer{margin:14px 3px 0;line-height:1.6}
@media(max-width:840px){.content{grid-template-columns:1fr}.hero:before{background-position:right center}.metrics div{padding-inline:18px}}
@media(max-width:560px){main{padding:12px 10px}.hero{min-height:202px;padding:62px 20px 24px;gap:8px}.hero:before{background-size:auto 100%;background-position:right center}.hero:after{background:linear-gradient(90deg,#102831f3,#102831d9 30%,#10283170 75%,#10283130)}.print{top:12px;right:12px}.game{font-size:14px}h1{font-size:clamp(28px,7.5vw,40px)}.metrics{grid-template-columns:1fr 1fr;gap:13px 0;padding:15px 4px}.metrics div:nth-child(3){border:0}.metrics dd{font-size:22px}.content{margin-top:12px;gap:12px}.chart-head{flex-wrap:wrap}.scroll{margin-top:12px}.panel{padding:17px}.axis{gap:9px}.scroll-hint{display:inline}.repo{font-size:11px}}
@media print{@page{size:A4 landscape;margin:9mm}*{print-color-adjust:exact}body{background:white}main{padding:0;width:100%}.cover{box-shadow:none;border-radius:8px}.hero{min-height:120px;padding:12px 24px}.hero:before{background-size:auto 148%}.print,details{display:none}.game{font-size:13px}h1{font-size:37px}.metrics{grid-template-columns:repeat(4,1fr);gap:0;padding:10px 0}.metrics div{padding-inline:23px}.metrics dd{font-size:22px}.content{grid-template-columns:minmax(0,2.2fr) minmax(0,1fr);gap:12px;margin-top:12px}.panel{padding:17px}.scroll{overflow:visible;margin-top:10px}svg{min-width:0}.entry{padding:6px 0}.summary{margin-top:6px}.means{margin:7px 0;padding:7px 10px}.note,footer,.sub,.chart-head p,.axis{font-size:11px}footer{margin-top:8px}}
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
        parts.append(f'<path d="M34 {y} H{width-3}" stroke="#c9d5cc"/>'
                     f'<text x="29" y="{y+4}" text-anchor="end">{tick}</text>')
    for index, day in enumerate(days):
        n = counts[day]
        x = 37 + pitch * index
        h = height * n / ceiling
        y = baseline - h
        emphasis = ' class="peak"' if n == peak else ""
        parts.append(f'<g{emphasis}><title>{day} · {n}회</title><rect x="{x}" y="{y}" '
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
<style>{REPORT_STYLE}</style></head><body><main>
<header class="cover"><div class="hero" style="{art_style}"><button class="print" onclick="window.print()">PDF / 인쇄</button>
<p class="game">용사가 지나간 자리</p><h1>Git 개발 활동 보고서</h1>
<p class="repo"><span>{project}</span><span>{branch} 브랜치</span><span>{revision[:7]}</span></p></div>
<dl class="metrics"><div><dt>첫 커밋</dt><dd>{first}</dd></div><div><dt>보고서 기준일</dt><dd>{as_of}</dd></div>
<div><dt>관찰 기간</dt><dd>{len(days)}<span class="unit">일</span></dd></div><div><dt>전체 커밋</dt><dd>{total}<span class="unit">회</span></dd></div></dl></header>
<div class="content"><section class="panel"><div class="chart-head"><div><h2>일별 커밋 추이</h2><p>{first:%Y.%m.%d} – {as_of:%Y.%m.%d}</p></div><span class="legend">최다 커밋일</span></div>
<div class="scroll" tabindex="0" role="region" aria-label="일별 커밋 그래프">{daily_chart(days, counts)}</div>
<div class="axis"><span>날짜별 커밋 수 (회)<span class="scroll-hint"> · 좌우로 보기</span></span><span>0회 날짜 포함</span></div>
<details><summary>날짜별 수치 보기</summary><table><thead><tr><th scope="col">날짜</th><th scope="col">커밋 수</th></tr></thead><tbody>{rows}</tbody></table></details></section>
<section class="panel"><h2>활동 요약</h2><dl class="summary">
<div class="entry"><dt>가장 활발한 날</dt><dd>{peaks} <span>· {peak}회</span></dd></div>
<div class="entry inline"><dt>활동일</dt><dd>{active}일 <span>({active/len(days):.1%})</span></dd></div></dl>
<dl class="means"><div><dt>하루 평균</dt><dd><strong>{total/len(days):.2f}회</strong><small>전체 {len(days)}일 기준</small></dd></div>
<div><dt>활동일 평균</dt><dd><strong>{total/active:.2f}회</strong><small>커밋한 {active}일 기준</small></dd></div></dl>
<dl><div class="entry inline"><dt>시각 이상 신호</dt><dd class="signal">{signals}건</dd></div></dl>
<p class="note">미래에 작성됐거나 작성·반영 시각이 24시간 이상 차이 나는 커밋을 셉니다. 신호만으로 조작 여부를 판단할 수 없습니다.</p></section></div>
<footer>표시한 커밋의 이력을 한국 시간 작성일로 집계했습니다. 관찰 기간에는 첫 커밋일과 보고서 기준일을 모두 포함합니다.</footer></main></body></html>"""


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
