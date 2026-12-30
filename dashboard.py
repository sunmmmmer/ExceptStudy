"""Build a standalone, offline HTML view of exported rows."""
from pathlib import Path
from html import escape
import csv
import sys


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build(out):
    rows = read(out/"handlers.csv")
    parts = ["""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ExceptStudy · 异常处理分支</title>
<style>
body{margin:4% auto;width:92%;max-width:1100px;font:16px/1.7 system-ui;color:#162d48}
h1{font-size:30px}b{color:#036d68} table{border-collapse:collapse;width:100%;font-size:14px}
td,th{padding:8px;text-align:left;border-bottom:1px solid #dee7ee;overflow-wrap:anywhere}
th{background:#193957;color:white;position:sticky;top:0}tr:nth-child(even){background:#f3f7fa}
input,select{padding:8px;margin:6px 8px 16px 0}meter{width:65%;margin-right:10px}
</style><body><b>EXCEPTSTUDY　/　静态分析</b><h1>各包的宽泛捕获比例</h1>
<p>按处理分支计数。宽泛捕获包括裸 except 以及显式匹配 Exception 或 BaseException 的分支。</p>
<table><tr><th>包名</th><th>文件</th><th>宽泛 / 总数</th><th style="width:42%">占比</th></tr>"""]
    for r in read(out/"summary.csv"):
        pct = float(r["broad_pct"] or 0)
        label = str(pct)+"%" if r["broad_pct"] else "—"
        parts.append(f'<tr><td>{escape(r["pkg"])}</td><td>{int(r["files"])}</td>'
                     f'<td>{int(r["broad_n"])} / {int(r["handlers"])}</td>'
                     f'<td><meter max="100" value="{pct}"></meter>{label}</td></tr>')
    parts.append("""</table><h2>分支明细</h2><input id="term" placeholder="搜索路径、作用域或类型">
<select id="mode"><option value="">全部</option><option value="bp">宽泛且仅 pass</option>
<option value="b">宽泛捕获</option><option value="r">含 raise</option>
<option value="p">仅 pass</option></select><b id="count"></b>
<table><thead><tr><th>路径与行号</th><th>作用域</th><th>捕获表达式</th><th>分支特征</th></tr></thead><tbody>""")
    for r in rows:
        tags = "".join(c for c,k in zip("bpr",("broad","pass_only","has_raise")) if int(r[k]))
        label = " · ".join(s for c,s in zip("bpr",("宽泛","仅 pass","含 raise")) if c in tags)
        values = [r["path"]+":"+r["line"], r["scope"], ("* " if int(r["star"]) else "")+r["caught"],label or "—"]
        parts.append(f'<tr data-tags="{tags}">'+''.join(f"<td>{escape(v)}</td>" for v in values)+"</tr>")
    parts.append("""</tbody></table><script>
const term=document.querySelector('#term'), mode=document.querySelector('#mode');
function filter(){
 let n=0;
 for(const row of document.querySelectorAll('[data-tags]')){
 row.hidden=!(row.dataset.tags.includes(mode.value) &&
 row.textContent.toLowerCase().includes(term.value.trim().toLowerCase()));
 if(!row.hidden)n++;
 }
 document.querySelector('#count').textContent=n+' 个分支';
}
term.oninput=mode.onchange=filter;filter();
</script></body></html>""")
    (out/"index.html").write_text("\n".join(parts),encoding="utf8")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv)>1 else "results"))
