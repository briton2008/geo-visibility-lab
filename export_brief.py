#!/usr/bin/env python3
"""Export a printable executive GEO visibility brief from dashboard data."""

import argparse
import html
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parent


def load_payload(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8").strip()
    if raw.startswith("window.GEO_ANSWER_DATA="):
        raw = raw[len("window.GEO_ANSWER_DATA=") :].rstrip(";").strip()
    return json.loads(raw)


def _fmt_metric(value: Any, suffix: str = "") -> str:
    if value is None:
        return "—"
    num = float(value)
    rendered = f"{int(num)}" if num.is_integer() else f"{num:.1f}"
    return f"{rendered}{suffix}"


def render_executive_brief_html(payload: Dict[str, Any], lang: str = "zh") -> str:
    is_en = lang == "en"
    brand = payload.get("brand", {})
    brand_name = brand.get("name") or "Monitored Brand"
    trend = (payload.get("trend") or [{}])[-1]
    records: List[Dict[str, Any]] = payload.get("records") or []
    available = [r for r in records if r.get("status") == "ok"]
    competitors = payload.get("competitorSummary") or []

    # Provider breakdown
    by_provider = defaultdict(list)
    for row in available:
        by_provider[row.get("modelLabel") or row.get("modelProvider") or "unknown"].append(row)
    provider_rows = []
    for label, rows in sorted(by_provider.items()):
        mentioned = [r for r in rows if (r.get("metrics") or {}).get("brand_mentioned")]
        ranks = [(r.get("metrics") or {}).get("brand_rank") for r in mentioned if (r.get("metrics") or {}).get("brand_rank") is not None]
        avg_score = sum(float((r.get("metrics") or {}).get("visibility_score") or 0.0) for r in rows) / len(rows)
        provider_rows.append((
            label,
            len(rows),
            round(len(mentioned) * 100 / len(rows), 1),
            round(sum(ranks) / len(ranks), 2) if ranks else None,
            round(avg_score, 1),
        ))

    # Missed prompts
    prompt_groups = defaultdict(list)
    for row in available:
        prompt_groups[row.get("prompt", "")].append(row)
    missed_prompts = []
    for prompt, rows in prompt_groups.items():
        hits = sum(1 for r in rows if (r.get("metrics") or {}).get("brand_mentioned"))
        if hits < len(rows):
            missed_prompts.append((prompt, hits, len(rows)))
    missed_prompts.sort(key=lambda item: (item[1], -item[2]))

    # Citation domains
    domain_counts: Counter = Counter()
    for row in available:
        for dom in (row.get("metrics") or {}).get("citation_domains") or []:
            domain_counts[dom] += 1

    title = (
        f"Executive GEO Visibility Brief — {brand_name}"
        if is_en
        else f"GEO 品牌可见度执行简报 — {brand_name}"
    )
    comp_html = "".join(
        f"<tr><td><strong>{html.escape(str(c.get('name', '')))}</strong>"
        f"{' (Target)' if is_en and c.get('isTargetBrand') else (' (目标品牌)' if c.get('isTargetBrand') else '')}</td>"
        f"<td>{_fmt_metric(c.get('mentionRate'), '%')}</td>"
        f"<td>{_fmt_metric(c.get('averageRank'))}</td>"
        f"<td>{int(c.get('mentionCount') or 0)}</td>"
        f"<td>{_fmt_metric(c.get('shareOfVoicePercent'), '%')}</td></tr>"
        for c in competitors
    ) or f"<tr><td colspan='5'>{'No competitor benchmark configured.' if is_en else '暂未配置竞品对比。'}</td></tr>"

    prov_html = "".join(
        f"<tr><td>{html.escape(label)}</td><td>{count}</td><td>{_fmt_metric(rate, '%')}</td>"
        f"<td>{_fmt_metric(rank)}</td><td>{_fmt_metric(score)}</td></tr>"
        for label, count, rate, rank, score in provider_rows
    )

    missed_html = "".join(
        f"<tr><td>{html.escape(prompt)}</td><td>{hits} / {total}</td></tr>"
        for prompt, hits, total in missed_prompts[:8]
    ) or f"<tr><td colspan='2'>{'All monitored prompts mentioned the brand.' if is_en else '所有监控问题均已提及品牌。'}</td></tr>"

    domain_html = ", ".join(f"{html.escape(dom)} ({cnt})" for dom, cnt in domain_counts.most_common(12)) or ("None" if is_en else "暂无")

    return f"""<!doctype html>
<html lang="{'en' if is_en else 'zh-CN'}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{html.escape(title)}</title>
<style>
  @page{{size:A4;margin:14mm 16mm}}
  *{{box-sizing:border-box}}
  body{{margin:0;padding:32px;font:13.5px/1.55 Inter,"PingFang SC","Microsoft YaHei",sans-serif;color:#122026;background:#f7faf9}}
  .sheet{{max-width:940px;margin:auto;background:#fff;border:1px solid #d5e2df;border-radius:14px;padding:30px}}
  header{{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;border-bottom:2px solid #063b33;padding-bottom:16px;margin-bottom:22px}}
  h1{{margin:0 0 6px;font-size:22px;color:#063b33}}
  .meta{{color:#51656c;font-size:12px}}
  .print-btn{{background:#063b33;color:#fff;border:0;border-radius:8px;padding:8px 14px;cursor:pointer;font-weight:600}}
  .kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:22px}}
  .kpi{{border:1px solid #dce7e4;border-radius:10px;padding:12px 14px;background:#f9fcfb}}
  .kpi span{{display:block;font-size:11px;color:#51656c}}
  .kpi strong{{display:block;margin-top:4px;font-size:22px;color:#063b33}}
  h2{{font-size:15px;color:#063b33;margin:20px 0 8px}}
  table{{width:100%;border-collapse:collapse;margin-bottom:16px}}
  th,td{{padding:9px 10px;border-bottom:1px solid #e1ebe8;text-align:left;font-size:12.5px}}
  th{{background:#f0f7f5;color:#28423d;font-weight:700}}
  .note{{padding:12px 14px;border-left:3px solid #0c745f;background:#f4faf8;color:#39524c;font-size:12px;margin-top:16px}}
  @media print{{body{{background:#fff;padding:0}}.sheet{{border:0;padding:0}}.print-btn{{display:none}}}}
</style>
</head>
<body>
<div class="sheet">
  <header>
    <div>
      <h1>{html.escape(title)}</h1>
      <div class="meta">{'Question Set' if is_en else '问题集'}: {html.escape(str((payload.get('questionSet') or {}).get('id', 'N/A')))} · {'Generated' if is_en else '生成时间'}: {html.escape(str(payload.get('generatedAt', 'N/A'))[:19])} · {'Scope' if is_en else '口径'}: {html.escape(str(payload.get('dataClassification', 'unknown')))}</div>
    </div>
    <button class="print-btn" onclick="window.print()">{'Print / Save PDF' if is_en else '打印 / 保存 PDF'}</button>
  </header>
  <section class="kpis">
    <div class="kpi"><span>{'Brand Mention Rate' if is_en else '品牌提及率'}</span><strong>{_fmt_metric(trend.get('mentionRate'), '%')}</strong></div>
    <div class="kpi"><span>{'Average Rank' if is_en else '平均位次'}</span><strong>{_fmt_metric(trend.get('averageRank'))}</strong></div>
    <div class="kpi"><span>{'Transparent Score' if is_en else '透明复现分'}</span><strong>{_fmt_metric(trend.get('averageScore'))}</strong></div>
    <div class="kpi"><span>{'Available Samples' if is_en else '有效回答样本'}</span><strong>{int(trend.get('availableCount') or len(available))} / {int(trend.get('answerCount') or len(records))}</strong></div>
  </section>
  <h2>{'Brand vs Competitor Share of Voice' if is_en else '品牌与竞品声量对比 (Share of Voice)'}</h2>
  <table><thead><tr><th>{'Entity' if is_en else '主体'}</th><th>{'Mention Rate' if is_en else '提及率'}</th><th>{'Avg Rank' if is_en else '平均排名'}</th><th>{'Total Mentions' if is_en else '总提及次数'}</th><th>{'Share of Voice' if is_en else '声量占比'}</th></tr></thead><tbody>{comp_html}</tbody></table>
  <h2>{'Provider Performance Breakdown' if is_en else '各模型表现拆解'}</h2>
  <table><thead><tr><th>{'Model' if is_en else '模型'}</th><th>{'Samples' if is_en else '有效样本'}</th><th>{'Mention Rate' if is_en else '提及率'}</th><th>{'Avg Rank' if is_en else '平均排名'}</th><th>{'Score' if is_en else '透明分'}</th></tr></thead><tbody>{prov_html}</tbody></table>
  <h2>{'Top Prompts Needing Improvement' if is_en else '待提升核心问题'}</h2>
  <table><thead><tr><th>{'Prompt' if is_en else '监控问题'}</th><th>{'Mentions' if is_en else '提及情况'}</th></tr></thead><tbody>{missed_html}</tbody></table>
  <div class="note"><strong>{'Cited Domains' if is_en else '高频引用域名'}:</strong> {domain_html}<br/><br/><strong>{'Methodology Boundary' if is_en else '证据边界声明'}:</strong> {'Unavailable provider samples are never filled with zero. Rankings reflect explicit recommended_entities within the configured prompt set.' if is_en else '不可用模型样本永不按 0 填充；排名与声量占比均严格依据固定问题集与结构化回答中的显式证据计算。'}</div>
</div>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Export executive GEO visibility brief as standalone HTML.")
    parser.add_argument("--input", default=str(ROOT / "web" / "answer-data.example.js"), help="Path to answer-data.js or JSON payload")
    parser.add_argument("--output", default=str(ROOT / "exports" / "geo-executive-brief.html"), help="Output HTML path")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh", help="Report language")
    args = parser.parse_args()

    payload = load_payload(Path(args.input))
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_executive_brief_html(payload, lang=args.lang), encoding="utf-8")
    print(f"Exported brief to {out_path}")


if __name__ == "__main__":
    main()
