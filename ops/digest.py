"""Render a self-contained HTML alternative for mail clients."""
from datetime import date
from html import escape
from pathlib import Path

from .kb import HOURS, KnowledgeBase


def render(kb, today):
    count, cost, missing = kb.bench_totals()
    long = kb.long_bench(90, today)
    amount = f"{cost:,.2f}".removesuffix(".00").replace(",", " ").replace(".", ",")
    notice = ""
    if missing:
        notice = f"""<div style="background:#fff5df;border-left:3px solid #e6a438;padding:12px 15px;
        margin:18px 0 0;color:#754408;font-size:14px;line-height:21px">
        <b>Сумма неполная.</b> Нет себестоимости для {escape(', '.join(missing))}.
        Расчёт охватывает {count-len(missing)} из {count} сотрудников.</div>"""
    rows = []
    cell = 'padding:13px 10px;border-bottom:1px solid #e2e8eb'
    for row, start, days in long:
        name = escape(row["name"].removesuffix(" (demo)"))
        rows.append(f"""<tr>
        <td style="{cell}"><b>{name}</b><br><span style="font-size:12px;color:#536879">{escape(row['id'])} · {escape(row['role'])}</span></td>
        <td align="center" style="{cell};color:#40556a;font-size:13px">{start:%d.%m.%Y}</td>
        <td align="right" style="{cell}"><span style="display:inline-block;background:#def4ef;
        color:#09665b;border-radius:6px;padding:5px 9px;font-weight:bold">{days}</span></td></tr>""")
    if not rows:
        rows.append(f'<tr><td colspan="3" style="{cell}">Нет сотрудников со сроком свыше 90 дней.</td></tr>')
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>OPS · Бенч на {today:%d.%m.%Y}</title>
<style>@media(max-width:480px){{.pad{{padding:19px 14px!important}} .data td,.data th{{padding:11px 5px!important}}
.big{{font-size:23px!important}} .frame{{padding:8px 3px!important}}}}</style></head>
<body style="margin:0;background:#eff3f6;color:#152f46;font:15px Arial,Helvetica,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#eff3f6"><tr>
<td class="frame" align="center" style="padding:24px 8px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#ffffff"
style="max-width:620px;border-radius:16px;overflow:hidden;text-align:left;font-family:Arial,Helvetica,sans-serif">
<tr><td class="pad" bgcolor="#132f46" style="padding:25px 30px;color:white">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="color:#80ead2;letter-spacing:2px;font-size:13px"><b>OPS</b> &nbsp; / &nbsp; РЕСУРСЫ</td>
<td align="right" style="font-size:13px;color:#d4e4ed">{today:%d.%m.%Y}</td></tr></table>
<h1 style="font-size:28px;line-height:34px;margin:17px 0 0;color:#ffffff">Сводка по бенчу</h1>
</td></tr>
<tr><td class="pad" style="padding:24px 30px">
<table width="100%" role="presentation" cellspacing="0" cellpadding="0"><tr>
<td width="35%" style="border-right:1px solid #dce6e9">
<span style="font-size:13px;color:#536879">На бенче</span>
<div class="big" style="font-weight:bold;font-size:29px;margin-top:5px">{count} <span style="font-size:16px">чел.</span></div></td>
<td style="padding-left:6%"><span style="font-size:13px;color:#536879">Затраты в месяц</span>
<div class="big" style="font-weight:bold;font-size:29px;margin-top:5px;color:#007466">{amount} <span style="font-size:16px">USD</span></div></td>
</tr></table>
{notice}
<h2 style="font-size:19px;line-height:26px;margin:26px 0 12px">На бенче дольше 90 дней <span style="color:#087669">· {len(long)}</span></h2>
<table class="data" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;font-size:14px;line-height:19px">
<thead><tr bgcolor="#eff4f7" style="font-size:12px;color:#455f72">
<th scope="col" align="left" style="padding:10px">Сотрудник</th>
<th scope="col" align="center" style="padding:10px">На бенче с</th>
<th scope="col" align="right" style="padding:10px">Дней</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p style="font-size:13px;line-height:20px;margin:18px 0 0;color:#536879">Расчёт за месяц
учитывает {HOURS} часов на человека без накладных расходов.</p></td></tr>
<tr><td bgcolor="#f8fafb" style="padding:15px 20px;color:#536879;font-size:12px;text-align:center">
OPS Assistant &nbsp; · &nbsp; Учебные данные &nbsp; · &nbsp; developers.csv</td></tr>
</table></td></tr></table></body></html>"""


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sample = render(KnowledgeBase(root / "data" / "kb_data.zip"), date.today())
    (root / "submission").mkdir(exist_ok=True)
    (root / "submission" / "digest-preview.html").write_text(sample, encoding="utf-8")
