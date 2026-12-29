#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""組出要上線的靜態網站。

1. 複製 site/（afallo2.com 原站的靜態複本，已套用修改）到 _site/
2. 把 content/reports/weekly、content/reports/scan 的 Markdown 報告，
   套上原站版型（取自 site/zh_tw/insights-and-news/），產生：
     /zh_tw/reports/            市場情報總覽
     /zh_tw/reports/weekly/     市場週報列表與各期
     /zh_tw/reports/scan/       碳市場掃描列表與各期
3. 在所有中文頁的主選單「聯繫我們」前面加上「市場情報」。

用法：python tools/build_site.py   （在倉庫根目錄執行；需要 pip install markdown）
"""
import html
import os
import re
import shutil
import urllib.parse
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "_site"
CONTENT = ROOT / "content" / "reports"
TEMPLATE = SITE / "zh_tw" / "insights-and-news" / "index.html"
BRAND = "奧森氧國際"
KINDS = {"weekly": "市場週報", "scan": "碳市場掃描"}

CSS = """
<style id="allo2-reports">
.allo2-reports{max-width:900px;margin:0 auto;padding:48px 20px 80px;font-size:17px;line-height:1.85;color:#333}
.allo2-reports h1{font-size:32px;line-height:1.4;margin:0 0 8px}
.allo2-reports h2{font-size:24px;margin:40px 0 12px}
.allo2-reports h3{font-size:20px;margin:28px 0 10px}
.allo2-reports .meta{color:#777;font-size:15px;margin-bottom:32px}
.allo2-reports table{border-collapse:collapse;width:100%;margin:16px 0;font-size:15px;display:block;overflow-x:auto}
.allo2-reports th,.allo2-reports td{border:1px solid #ddd;padding:8px 10px;vertical-align:top}
.allo2-reports th{background:#f4f7f5}
.allo2-reports ul.list{list-style:none;padding:0}
.allo2-reports ul.list li{border-bottom:1px solid #eee;padding:18px 0}
.allo2-reports ul.list a{font-size:19px;font-weight:600}
.allo2-reports .summary{color:#555;margin-top:4px}
.allo2-reports .tabs a{margin-right:20px;font-weight:600}
.allo2-reports a{word-break:break-word;color:#0b6fa8;text-decoration:underline}
.allo2-reports li:target{background:#fff6d6}
.allo2-reports sup.cite{font-size:.68em;line-height:0;vertical-align:super;margin-left:1px;white-space:nowrap;color:#0b6fa8}
.allo2-reports sup.cite a{text-decoration:none;word-break:normal}
.allo2-reports sup.cite a:hover{text-decoration:underline}
</style>
"""


def split_fm(md):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", md.replace("\r\n", "\n"), re.S)
    if not m:
        return {}, md
    fm = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        fm[k.strip()] = v.strip().strip('"').replace('\\"', '"')
    return fm, m.group(2)


def load(kind):
    items = []
    d = CONTENT / kind
    if not d.is_dir():
        return items
    for f in sorted(d.glob("*/index.md")):
        fm, body = split_fm(f.read_text(encoding="utf-8"))
        items.append({"slug": f.parent.name, "dir": f.parent, "title": fm.get("title", f.parent.name),
                      "date": fm.get("date", f.parent.name), "summary": fm.get("summary", ""), "body": body})
    return sorted(items, key=lambda x: x["date"], reverse=True)


def page(template, title, inner):
    t = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title)}｜{BRAND}</title>", template, count=1, flags=re.S)
    t = re.sub(r'(<meta[^>]+(?:og:title|twitter:title)[^>]+content=")[^"]*', lambda m: m.group(1) + html.escape(title), t)
    t = re.sub(r'<link rel="canonical"[^>]*>', "", t)
    t = t.replace("</head>", CSS + "</head>", 1)
    t = re.sub(r'(<main id="main"[^>]*>).*?(</main>)', lambda m: m.group(1) + f'<div class="allo2-reports">{inner}</div>' + m.group(2), t, count=1, flags=re.S)
    return t


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def tabs():
    return '<p class="tabs">' + "".join(f'<a href="/zh_tw/reports/{k}/">{v}</a>' for k, v in KINDS.items()) + "</p>"


def load_pages():
    """content/pages/<網址代號>/index.md：自訂的中文介紹頁，產生 /zh_tw/<網址代號>/，並加進主選單。"""
    out = []
    d = ROOT / "content" / "pages"
    for f in sorted(d.glob("*/index.md")) if d.is_dir() else []:
        fm, body = split_fm(f.read_text(encoding="utf-8"))
        out.append({"slug": f.parent.name, "title": fm.get("title", f.parent.name),
                    "menu": fm.get("menu") or fm.get("title", f.parent.name), "body": body,
                    "submenu": fm.get("submenu", ""), "en": None})
        en = f.parent / "index.en.md"
        if en.is_file():
            efm, ebody = split_fm(en.read_text(encoding="utf-8"))
            out[-1]["en"] = {"title": efm.get("title", f.parent.name),
                             "menu": efm.get("menu") or efm.get("title", f.parent.name), "body": ebody}
    return out


PAGES = load_pages()


def add_menu(text):
    """在中文主選單「聯繫我們」前加自訂介紹頁與「市場情報」（桌機、平板、手機三組選單都加）。"""
    links = [(f"/zh_tw/{pg['slug']}/", pg["menu"]) for pg in PAGES if not pg["submenu"]] + [("/zh_tw/reports/", "市場情報")]
    # submenu: services 的頁面放進「服務與專案」下拉選單（含頁尾同一組清單），排在「我們的碳權專案」前面
    sub = re.compile(r'<li class="elementor-icon-list-item[^"]*">\s*<a href="(?:/zh_tw/what-we-do/)?#Our-Project">.*?</li>', re.S)  # 含服務頁內的頁內子選單
    for pg in PAGES:
        if pg["submenu"] == "services":
            text = sub.sub(lambda m: re.sub(r'href="[^"]*"', f'href="/zh_tw/what-we-do/#{HOTSPOT_ANCHOR}"', re.sub(
                r'(<span class="elementor-icon-list-text">)[^<]*', lambda s: s.group(1) + html.escape(pg["menu"]), m.group(0)), count=1) + m.group(0), text)
    item = "".join('<li class="e-n-menu-item"><div class="e-n-menu-title elementor-animation-float">'
                   f'<a class="e-n-menu-title-container e-focus e-link" href="{h}">'
                   f'<span class="e-n-menu-title-text">{html.escape(l)}</span></a></div></li>' for h, l in links)
    pat = re.compile(r'(<li class="e-n-menu-item">(?:(?!</li>).)*?href="/zh_tw/contact-us/")', re.S)
    text = pat.sub(lambda m: item + m.group(1), text)
    # 舊式選單（頁尾、行動選單）
    pat2 = re.compile(r'(<li id="menu-item-\d+"[^>]*><a href="/zh_tw/contact-us/">)')
    old_items = "".join(f'<li class="menu-item"><a href="{h}">{html.escape(l)}</a></li>' for h, l in links)
    text = pat2.sub(lambda m: old_items + m.group(1), text)
    return add_footer(text, zh=True)


SEARCH_JS = """
<script id="allo2-search">
(function(){
  var zh = location.pathname.indexOf('/zh_tw/') === 0;
  var base = zh ? '/zh_tw/search/' : '/search/';
  var s = new URLSearchParams(location.search).get('s');
  if (s !== null && location.pathname.indexOf('/search/') < 0) { location.replace(base + '?q=' + encodeURIComponent(s)); return; }
  document.addEventListener('submit', function(e){
    var f = e.target;
    if (f.getAttribute('role') === 'search' || f.querySelector('input[name="s"]')) {
      e.preventDefault();
      var q = (f.querySelector('input[name="s"]') || {}).value || '';
      location.href = base + '?q=' + encodeURIComponent(q.trim());
    }
  }, true);
  var box = document.getElementById('allo2-search-results');
  if (!box) return;
  var q = (new URLSearchParams(location.search).get('q') || '').trim();
  var input = document.getElementById('allo2-search-q'); if (input) input.value = q;
  if (!q) { box.innerHTML = '<p>' + (zh ? '請輸入關鍵字。' : 'Please enter a keyword.') + '</p>'; return; }
  fetch('/search-index.json').then(function(r){ return r.json(); }).then(function(idx){
    var terms = q.toLowerCase().split(/\\s+/).filter(Boolean);
    var hits = idx.filter(function(p){ return (p.u.indexOf('/zh_tw/') === 0) === zh; }).map(function(p){
      var hay = (p.t + ' ' + p.x).toLowerCase(), score = 0;
      for (var i = 0; i < terms.length; i++) { var n = hay.split(terms[i]).length - 1; if (!n) return null; score += n + (p.t.toLowerCase().indexOf(terms[i]) >= 0 ? 20 : 0); }
      var at = hay.indexOf(terms[0]); var snip = p.x.substr(Math.max(0, at - 40), 160);
      return {p: p, score: score, snip: snip};
    }).filter(Boolean).sort(function(a, b){ return b.score - a.score; });
    var esc = function(s){ return s.replace(/[&<>"]/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); };
    box.innerHTML = '<p class="meta">' + (zh ? '找到 ' + hits.length + ' 筆' : hits.length + ' result(s)') + '</p><ul class="list">' +
      hits.map(function(h){ return '<li><a href="' + h.p.u + '">' + esc(h.p.t) + '</a><div class="summary">…' + esc(h.snip) + '…</div></li>'; }).join('') + '</ul>';
  });
})();
</script>
"""


# 聯絡／訂閱表單：靜態站沒有後台，改成開啟訪客自己的郵件程式寄到公司信箱
# （2026-12-04 wilson 決定用寄信方式、不用第三方表單服務）。
# 信箱拆開組字，避免被爬蟲直接抓去寄垃圾信。
FORM_JS = """
<script id="allo2-forms">
(function(){
  var to = ['tcwang', 'afallo2.com'].join('@');
  var zh = location.pathname.indexOf('/zh_tw/') === 0;
  document.addEventListener('submit', function(e){
    var f = e.target;
    if (!f.classList || !f.classList.contains('elementor-form') || f.querySelector('input[name="s"]')) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (f.reportValidity && !f.reportValidity()) return;
    var lines = [], trap = false;
    f.querySelectorAll('input, textarea, select').forEach(function(el){
      if (!el.name || el.name.indexOf('form_fields') !== 0) return;
      if (el.style.display === 'none') { if (el.value) trap = true; return; }  // 防機器人欄位
      if ((el.type === 'checkbox' || el.type === 'radio') && !el.checked) return;
      var lab = f.querySelector('label[for="' + el.id + '"]');
      var name = ((lab && lab.textContent) || el.placeholder || el.name).trim();
      if (el.value.trim()) lines.push(name + '：' + el.value.trim());
    });
    if (trap) return;
    var news = /newsletter/i.test(f.getAttribute('name') || '');
    var subject = news ? (zh ? '網站訂閱電子報' : 'Newsletter subscription (website)')
                       : (zh ? '網站聯絡表單' : 'Contact form (website)');
    location.href = 'mailto:' + to + '?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(lines.join('\\n'));
    var msg = document.createElement('div');
    msg.style.cssText = 'margin-top:12px;padding:10px 14px;background:#eef6f1;color:#1d5c3f;border-radius:6px;font-size:15px';
    msg.textContent = zh ? '已開啟您的郵件程式，請按「傳送」完成寄出。若沒有反應，請直接來信 ' + to
                         : 'Your email app has opened. Please press Send to finish. If nothing happened, email us at ' + to;
    var old = f.querySelector('.allo2-form-msg'); if (old) old.remove();
    msg.className = 'allo2-form-msg'; f.appendChild(msg);
  }, true);
})();
</script>
"""


def div_end(t, start):
    """回傳從 start 開始的 <div ...> 對應的 </div> 結尾位置。"""
    depth, i = 0, start
    for m in re.compile(r"<div\b|</div>").finditer(t, start):
        depth += 1 if m.group(0) == "<div" else -1
        if depth == 0:
            return m.end()
    return -1


def element(t, eid, start=0):
    s = t.find(f'<div class="elementor-element elementor-element-{eid} ', start)
    return (s, div_end(t, s)) if s >= 0 else (-1, -1)


TEAM_CSS = """<style id="allo2-team">
.allo2-team .elementor-flip-box__image img{width:100%;height:auto;aspect-ratio:380/252;object-fit:cover;object-position:center 25%}
</style>"""


# 自動翻譯時公司名稱不翻（2026-12-04 wilson）：內文裡的 AllO2／ALLO2／奧森氧…包成 notranslate
BRAND_RE = re.compile(r"(奧森氧(?:國際股份有限公司|國際|整合科技)?|All ?O2|ALLO2|AllO₂)")


def protect_brand(text):
    b = text.find("<body")
    if b < 0:
        return text
    head, body = text[:b], text[b:]
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>|<textarea\b.*?</textarea>|<[^>]+>)", body, flags=re.S)
    for i in range(0, len(parts), 2):  # 偶數位置是標籤之間的文字
        if parts[i].strip():
            parts[i] = BRAND_RE.sub(r'<span class="notranslate">\1</span>', parts[i])
    # 頁首 logo 加上限（2026-12-07 wilson 反映在某些螢幕寬度下 logo 被放到半個畫面大；原站桌機約 86px）
    css = ('<style id="allo2-brand">html.translated-ltr span.notranslate{margin:0 .25em}'
           '.elementor-element-f8d567c img,.elementor-element-40d4a1b img,.elementor-element-0521116 img'
           '{max-width:100px!important;height:auto!important}</style>')
    return head.replace("</head>", css + "</head>", 1) + "".join(parts)


# 關於頁「重要發展歷程」2024 年之後補上的項目（2026-12-04 wilson 提供）
MILESTONES = {
    "zh": [("2025 年", "莫三比克專案進行可行性評估。"),
           ("2026 年", "肯亞專案進行可行性評估。")],
    "en": [("2025", "Conducted a project feasibility assessment in Mozambique."),
           ("2026", "Project feasibility assessment in Kenya.")],
}


def add_milestones(text, lang):
    s, e = element(text, "34c8983")
    if s < 0 or "allo2-milestone" in text:
        return text
    block = text[s:e]
    extra = ""
    for title, desc in MILESTONES[lang]:
        b = block.replace('elementor-widget-image-box"', 'elementor-widget-image-box allo2-milestone"', 1)
        b = re.sub(r'(<div class="elementor-image-box-title">)[^<]*', lambda m: m.group(1) + html.escape(title), b, count=1)
        b = re.sub(r'(<p class="elementor-image-box-description">).*?(</p>)', lambda m: m.group(1) + html.escape(desc) + m.group(2), b, count=1, flags=re.S)
        extra += b
    return text[:e] + extra + text[e:]


def add_team(text, lang):
    """關於頁：在「顧問」區塊（01b559d）後面複製一份，做成「團隊」區塊；成員來自 content/team.json。"""
    import json
    f = ROOT / "content" / "team.json"
    s, e = element(text, "01b559d")
    if not f.is_file() or s < 0 or 'id="allo2-team"' in text:
        return text
    team = json.loads(f.read_text(encoding="utf-8"))
    block = text[s:e]
    block = block.replace('e-con-boxed e-con e-parent"', 'e-con-boxed e-con e-parent allo2-team"', 1)
    block = re.sub(r'(<h2 class="elementor-heading-title[^>]*>)[^<]*', lambda m: m.group(1) + html.escape(team["heading"][lang]), block, count=1)
    for grid in ("8c80c0f", "9bbe52a"):
        gs, ge = element(block, grid)
        g = block[gs:ge]
        first = re.search(r'<div class="elementor-element elementor-element-\w+ [^"]*elementor-widget-flip-box"', g)
        cs = first.start(); ce = div_end(g, cs)
        card = g[cs:ce]
        cards = ""
        for p in team["members"]:
            c = re.sub(r"<img [^>]*>", f'<img loading="lazy" decoding="async" src="{html.escape(p["photo"])}" class="attachment-full size-full" alt="照片" />', card, count=1)
            role, name = html.escape(p["role"]), html.escape(p["name"])
            if grid == "8c80c0f":   # 桌機：標題與單位在同一個 description 裡
                c = re.sub(r'(<div class="elementor-flip-box__layer__title">).*?(</div>).*?(</div>)',
                           lambda m: f'{m.group(1)}\n<span style="color:#0c9180">{role}</span>   {name}\n{m.group(2)}{m.group(3)}', c, count=1, flags=re.S)
            else:                   # 手機：標題、description 分開
                c = re.sub(r'(<div class="elementor-flip-box__layer__title">).*?(</div>)',
                           lambda m: f'{m.group(1)}<span style="color:#0c9180">{role}</span><br>{name}{m.group(2)}', c, count=1, flags=re.S)
                c = re.sub(r'(__front.*?<div class="elementor-flip-box__layer__description">).*?(</div>)',
                           lambda m: m.group(1) + m.group(2), c, count=1, flags=re.S)
            c = re.sub(r'(__back.*?<div class="elementor-flip-box__layer__description">).*?(</div>)',
                       lambda m: m.group(1) + html.escape(p["quote"]) + m.group(2), c, count=1, flags=re.S)
            cards += c
        # 換掉格線裡原本所有卡片
        inner_start = g.find(">") + 1
        g2 = g[:inner_start] + cards + "</div>"
        block = block[:gs] + g2 + block[ge:]
    text = text[:e] + block + text[e:]
    return text.replace("</head>", TEAM_CSS + "</head>", 1)


def page_text(t):
    m = re.search(r'<main id="main"[^>]*>(.*?)</main>', t, re.S)
    body = m.group(1) if m else t
    body = re.sub(r"<(script|style|form|nav)[^>]*>.*?</\1>", " ", body, flags=re.S)
    body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    return re.sub(r"\s+", " ", body).strip()


COLLAPSE_CSS = ("<style>.allo2-sec{border-top:1px solid #dde3ea;margin:0}.allo2-sec>summary{cursor:pointer;list-style:none;"
                "display:flex;align-items:center;gap:10px;padding:6px 0}.allo2-sec>summary::-webkit-details-marker{display:none}"
                ".allo2-sec>summary::before{content:'▶';font-size:12px;color:#0b5ea8;transition:transform .2s}"
                ".allo2-sec[open]>summary::before{transform:rotate(90deg)}.allo2-sec>summary h2{margin:12px 0}"
                ".allo2-toggle{margin:8px 0 4px;padding:4px 14px;border:1px solid #0b5ea8;border-radius:16px;"
                "background:#fff;color:#0b5ea8;cursor:pointer;font-size:14px}</style>")
COLLAPSE_JS = ("<script>(function(){var d=document.querySelectorAll('.allo2-sec');var b=document.querySelector('.allo2-toggle');"
               "if(b)b.onclick=function(){var o=b.dataset.open!=='1';d.forEach(function(x){x.open=o});"
               "b.dataset.open=o?'1':'0';b.textContent=o?'全部收合':'全部展開'};"
               "function op(id,go){var t=id&&document.getElementById(id);var p=t&&t.closest('.allo2-sec');"
               "if(p)p.open=true;if(t&&go)t.scrollIntoView({behavior:'smooth',block:'center'});return t}"
               "if(location.hash)op(decodeURIComponent(location.hash.slice(1)),true);"
               "addEventListener('hashchange',function(){op(decodeURIComponent(location.hash.slice(1)),true)});"
               "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a');"
               "var h=a&&a.getAttribute('href')||'';if(h.charAt(0)!=='#'||h.length<2)return;"
               "var t=document.getElementById(decodeURIComponent(h.slice(1)));if(!t||!t.closest('.allo2-sec'))return;"
               "e.preventDefault();e.stopImmediatePropagation();op(t.id,true);history.replaceState(null,'',h)},true)})();</script>")


def collapse_sections(body):
    """週報的「1.」「2.」…編號大項改成可收合（預設收起來）。用 details/summary，內容仍在 HTML 裡，搜尋引擎讀得到。"""
    parts = re.split(r"(?=<h2[ >])", body)
    out, n = [], 0
    for part in parts:
        m = re.match(r"(<h2[^>]*>\s*(?:\d+\.|資料來源)[^<]*(?:<[^/][^>]*>[^<]*</[^>]+>[^<]*)*</h2>)(.*)", part, re.S)
        if m:
            n += 1
            out.append(f'<details class="allo2-sec"><summary>{m.group(1)}</summary>{m.group(2)}</details>')
        else:
            out.append(part)
    if not n:
        return body
    html_out = "".join(out)
    first = html_out.find('<details class="allo2-sec">')
    btn = '<button type="button" class="allo2-toggle">全部展開</button>'
    return COLLAPSE_CSS + html_out[:first] + btn + html_out[first:] + COLLAPSE_JS


def build_search(template_zh, template_en):
    import json
    idx, seen = [], set()
    for f in sorted(OUT.rglob("index.html"), key=lambda p: len(p.parts)):
        rel = f.relative_to(OUT).as_posix()
        if rel.startswith(("wp-", "search/", "zh_tw/search/", "author/", "zh_tw/author/")) or "/page/" in rel:
            continue
        t = f.read_text(encoding="utf-8")
        tm = re.search(r"<title>(.*?)</title>", t, re.S)
        title = html.unescape(tm.group(1)).strip() if tm else rel
        text = page_text(t)[:4000]
        if (title, text[:500]) in seen:  # 同一頁有兩個網址時只留一筆
            continue
        seen.add((title, text[:500]))
        idx.append({"u": "/" + rel[: -len("index.html")], "t": title, "x": text})
    (OUT / "search-index.json").write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    form = ('<form action="{a}" method="get" style="margin:0 0 24px"><input id="allo2-search-q" name="q" '
            'style="padding:8px 12px;width:70%;max-width:420px;border:1px solid #ccc"> '
            '<button type="submit" style="padding:8px 18px">{b}</button></form>')
    zh = page(template_zh, "搜尋", "<h1>搜尋</h1>" + form.format(a="/zh_tw/search/", b="搜尋") + '<div id="allo2-search-results"></div>')
    en = page(template_en, "Search", "<h1>Search</h1>" + form.format(a="/search/", b="Search") + '<div id="allo2-search-results"></div>')
    en = en.replace(f"｜{BRAND}</title>", " - All O2</title>")
    write(OUT / "zh_tw" / "search" / "index.html", zh)
    write(OUT / "search" / "index.html", en)
    return len(idx)


# 2026-12-07 wilson：服務與專案頁內文也要有「熱點風險評估」一段（和顧問服務、碳權開發並列），不必另點進去才看得到。
HOTSPOT_ANCHOR = "Hotspot-Risk-Assessment"
HOTSPOT_SECTION = {
    "zh": {
        "h2": "熱點風險評估",
        "html": "<p>企業的廠區、供應商，甚至購買的綠電憑證所對應的發電場址，都座落在真實的土地上。熱點風險評估報告用地理位置，找出這些地點周邊的保護區、重要生物多樣性地區、缺水流域與高災害風險區域，讓您知道該優先關注哪裡。</p>"
                "<h3><span style=\"color: #006da7;\">適合誰</span></h3>"
                "<p>準備依循 TNFD（自然相關財務揭露）框架揭露的企業、想掌握供應鏈場址自然風險的採購與永續團隊，以及採購綠電憑證、希望事先避開高自然風險發電場址的企業。</p>"
                "<h3><span style=\"color: #006da7;\">我們怎麼做、您會拿到</span></h3>"
                "<p>我們盤點您的場址並轉成地理座標，套疊保護區、生物多樣性、水資源與自然災害等空間資料，依風險高低篩出優先關注的熱點，對應 TNFD LEAP 方法中的「定位（Locate）」階段。您會拿到場址風險地圖與優先關注清單、各熱點的風險說明與資料來源，以及可用於永續報告書或 TNFD 揭露的素材與後續行動建議。</p>",
        "more": "了解更多", "url": "/zh_tw/hotspot-risk-assessment/",
    },
    "en": {
        "h2": "Hotspot Risk Assessment",
        "html": "<p>Factories, suppliers, and even the power plants behind the green energy certificates a company buys all sit on real land. Our Hotspot Risk Assessment Report uses location data to find which of these sites are near protected areas, key biodiversity areas, water-stressed basins, or zones with high natural-hazard risk, so you know which sites to look at first.</p>"
                "<h3><span style=\"color: #006da7;\">Who it is for</span></h3>"
                "<p>Companies preparing disclosures under the TNFD (Taskforce on Nature-related Financial Disclosures) framework, procurement and sustainability teams that want to understand nature-related risks across supplier sites, and companies buying green energy certificates that want to avoid power plants with high nature-related risk.</p>"
                "<h3><span style=\"color: #006da7;\">How we work and what you receive</span></h3>"
                "<p>We map your sites to geographic coordinates, overlay spatial data on protected areas, biodiversity, water resources, and natural hazards, and rank sites by risk level, in line with the \"Locate\" phase of the TNFD LEAP approach. You receive a site risk map and priority list, a risk explanation and data sources for each hotspot, and material you can use in sustainability reports or TNFD disclosures, plus recommended next steps.</p>",
        "more": "Learn more", "url": "/hotspot-risk-assessment/",
    },
}


def add_hotspot_section(text, lang):
    """服務與專案頁：複製「碳權開發」那一段（標題區＋圖文區），改成熱點風險評估，放在「我們的碳權專案」前面。"""
    if f'id="{HOTSPOT_ANCHOR}"' in text:
        return text
    a = text.find('id="Project-Development"')
    b = text.find('id="Our-Project"')
    if a < 0 or b < 0:
        return text
    par = re.compile(r'<div class="elementor-element elementor-element-\w+ e-flex e-con-boxed e-con e-parent"')
    starts = [m.start() for m in par.finditer(text)]
    s = max(x for x in starts if x < a)
    e = max(x for x in starts if x < b)
    block = text[s:e]
    c = HOTSPOT_SECTION[lang]
    block = block.replace('id="Project-Development"', f'id="{HOTSPOT_ANCHOR}"', 1)
    block = re.sub(r'(<h2 class="elementor-heading-title[^>]*>)[^<]*(</h2>)', lambda m: m.group(1) + c["h2"] + m.group(2), block, count=1)
    block = re.sub(r'<img [^>]*>', '<img loading="lazy" decoding="async" width="400" height="400" src="/wp-content/uploads/2026/12/hotspot-icon.png" class="attachment-large size-large" alt="">', block, count=1)
    block = re.sub(r'(<div class="elementor-element elementor-element-\w+ elementor-widget elementor-widget-text-editor"[^>]*>\s*<div class="elementor-widget-container">).*?(</div>\s*</div>)',
                   lambda m: m.group(1) + c["html"] + m.group(2), block, count=1, flags=re.S)
    block = re.sub(r'(<a class="elementor-button elementor-button-link[^"]*" href=")[^"]*', lambda m: m.group(1) + c["url"], block, count=1)
    block = re.sub(r'(<span class="elementor-button-text">)[^<]*', lambda m: m.group(1) + c["more"], block, count=1)
    return text[:e] + block + text[e:]


def add_submenu_en(text):
    """英文頁：有英文版的 submenu: services 頁面，放進 What We Do 下拉選單（含頁尾），排在 Our Project 前面。"""
    sub = re.compile(r'<li class="elementor-icon-list-item[^"]*">\s*<a href="(?:/what-we-do/)?#Our-Project">.*?</li>', re.S)  # 含服務頁內的頁內子選單
    for pg in PAGES:
        if pg["submenu"] == "services" and pg["en"]:
            label = html.escape(pg["en"]["menu"])
            text = sub.sub(lambda m: re.sub(r'href="[^"]*"', f'href="/what-we-do/#{HOTSPOT_ANCHOR}"', re.sub(
                r'(<span class="elementor-icon-list-text">)[^<]*', lambda s: s.group(1) + label, m.group(0)), count=1) + m.group(0), text)
    return text


CITE = re.compile(r"〔(\d+)〕")
URL = re.compile(r'(?<!href=")(?<!">)(https?://[^\s<>"）)]+)')


def link_sources(body):
    """報告內文：網址變成可點的連結；〔1〕這類引註連到文末「資料來源」第 1 筆。"""
    body = URL.sub(lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener">{m.group(1)}</a>', body)
    i = body.find("資料來源</h2>")
    if i >= 0:
        head, tail = body[:i], body[i:]
        s = tail.find("<ol")
        if s >= 0:
            e = tail.find("</ol>", s)
            n = [0]
            def li(m):
                n[0] += 1
                return f'<li id="ref-{n[0]}"'
            tail = tail[:s] + re.sub(r"<li(?=>)", li, tail[s:e]) + tail[e:]
        # 2026-12-15 wilson：引註編號縮小成上標；連續引註合併為 [1,2,3] 一組
        def cites(m):
            nums = CITE.findall(m.group(0))
            links = ",".join(f'<a href="#ref-{n}">{n}</a>' for n in nums)
            return f'<sup class="cite">[{links}]</sup>'
        head = re.sub(r"(?:〔\d+〕)+", cites, head)
        body = head + tail
    return body


def add_footer(text, zh):
    """頁尾「Insights & News」和「聯繫我們／Contact Us」中間，加市場週報、碳市場掃描（沿用同一個標題樣式）。
    報告只有中文，英文頁的連結也指到中文報告。"""
    foot = re.compile(r'(<div class="elementor-element elementor-element-87e9b2d .*?</h2>\s*</div>\s*</div>)', re.S)
    links = ((("/zh_tw/reports/weekly/", "市場週報"), ("/zh_tw/reports/scan/", "碳市場掃描")) if zh else
             (("/zh_tw/reports/weekly/", "Weekly Market Report"), ("/zh_tw/reports/scan/", "Carbon Market Scan")))
    if any(pg["slug"] == "faq" for pg in PAGES):
        links += ((("/zh_tw/faq/", "常見問題"),) if zh else (("/faq/", "FAQ"),))

    def extra(m):
        block = m.group(1)
        out = ""
        for href, label in links:
            out += re.sub(r'<a href="[^"]*contact-us/">.*?</a>', f'<a href="{href}">{label}</a>', block, count=1, flags=re.S)
        news = re.sub(r'<a href="[^"]*contact-us/">.*?</a>',
                      f'<a href="{"/zh_tw" if zh else ""}/insights-and-news/">{"觀點與動態" if zh else "Insights &amp; News"}</a>',
                      block, count=1, flags=re.S)
        return news + out + block
    return fix_footer(foot.sub(extra, text, count=1))


FOOTER_CSS = ("<style>.elementor-element-9b82070{display:none}"
              ".elementor-element-87e9b2d .elementor-heading-title,.elementor-element-3130697 .elementor-heading-title"
              "{font-size:16px!important;font-weight:400!important;line-height:28.8px!important}"
              ".elementor-element-87e9b2d,.elementor-element-3130697{margin:0!important}"
              ".elementor-element-87e9b2d>.elementor-widget-container,.elementor-element-3130697>.elementor-widget-container"
              "{margin:0!important;padding:2.5px 0!important}"
              ".elementor-element-87e9b2d~.elementor-element-87e9b2d,.elementor-element-3130697{margin-top:-20px!important}</style>")


def fix_footer(text):
    """頁尾每欄只留一個大標題：第一欄「服務與專案」、第二欄「合作機會」、第三欄「關於 AllO2」；其他連結一律小字。"""
    h2 = lambda eid: re.search(r'(<div class="elementor-element elementor-element-' + eid + r' .*?<h2[^>]*>)(.*?)(</h2>)', text, re.S)
    about, svc, news = h2("5367941"), h2("9b82070"), h2("a60c7ab")
    if not (about and svc and news):
        return text
    about_in, svc_in = about.group(2), svc.group(2)
    text = text.replace(news.group(0), news.group(1) + about_in + news.group(3), 1)
    text = text.replace(about.group(0), about.group(1) + svc_in + about.group(3), 1)
    return text.replace("</head>", FOOTER_CSS + "</head>", 1)


# 2026-12-07：正式站 afallo2.com、測試站 www.clouding-media.com 用同一份程式建置，網址依 GitHub 專案名稱判斷。
def site_url():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if repo.endswith("/clouding-media-site"):
        return "https://www.clouding-media.com"
    return "https://afallo2.com"


# 2026-12-07 SEO／GEO 健檢：結構化資料、hreflang、描述、H1、llms.txt。只用網站上已有、或使用者確認過的公司資料，不新增數據。
ORG_SAME_AS = ["https://www.facebook.com/profile.php?id=61571855224086",
               "https://www.instagram.com/allo2_2020/",
               "https://www.youtube.com/channel/UChk_j94mKLTWlDDQ1aYPivw"]
ORG_LEGAL = "奧森氧國際股份有限公司"
ORG_ALT = ["AllO2", "ALLO2", "奧森氧國際"]


def org_ld(base):
    return {"@type": "Organization", "@id": f"{base}/#organization", "name": "AllO2 奧森氧國際",
            "legalName": ORG_LEGAL, "alternateName": ORG_ALT, "url": f"{base}/",
            "logo": f"{base}/wp-content/uploads/2024/11/home-logo-icon-150x150.png",
            "email": "tcwang@afallo2.com", "sameAs": ORG_SAME_AS}


def fix_rankmath_ld(block, base, title=""):
    """原站外掛產生的 JSON-LD：Person 改成 Organization、補正式名稱與社群連結、相對網址改絕對網址。"""
    import json
    try:
        data = json.loads(block)
    except ValueError:
        return block
    def walk(o):
        if isinstance(o, dict):
            if o.get("@type") == "Person" and o.get("name") not in ("AllO2", "奧森氧國際"):
                o.clear()  # 原站文章作者是架站帳號，改成公司
                o["@id"] = f"{base}/#organization"
                return
            if o.get("@type") in (["Person", "Organization"], "Person"):
                o["@type"] = "Organization"
                o.update({k: v for k, v in org_ld(base).items() if k not in ("@id", "@type", "name")})
            if o.get("@type") == "WebPage" and title:
                o["name"] = title
            if o.get("@type") == "WebPage" and title and "headline" in o:
                o.pop("headline")
            if o.get("@type") == "Article":
                o["@type"] = "WebPage"
                o.pop("headline", None)
                if title:
                    o["name"] = title
            for k, v in list(o.items()):
                if isinstance(v, str) and v.startswith("/") and k in ("@id", "url", "contentUrl", "item"):
                    o[k] = base + v
                else:
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(data)
    return json.dumps(data, ensure_ascii=False)


def build_meta(base):
    import json
    n = 0
    seo = report_seo()
    for f in OUT.rglob("index.html"):
        rel = f.parent.relative_to(OUT).as_posix()
        path = "/" if rel == "." else f"/{rel}/"
        url = base + urllib.parse.quote(path)
        t = f.read_text(encoding="utf-8")
        if path.startswith("/wp-content/"):
            continue
        t2 = re.sub(r'<link rel="alternate" type="application/rss\+xml"[^>]*>\s*', "", t)  # 靜態站沒有 RSS
        t2 = t2.replace('<link rel="canonical" href="' + chr(92) + '/', '<link rel="canonical" href="/')  # 原站分頁的 canonical 有跳脫斜線
        t2 = re.sub(r'(<link rel="canonical" href=")/', lambda mm: mm.group(1) + base + "/", t2)
        if re.match(r"^/(zh_tw/)?author/", path) and 'name="robots"' not in t2:
            t2 = t2.replace("<head>", '<head><meta name="robots" content="noindex, follow">', 1)
        if not re.search(r'<meta name="description" content="[^"]{20,}', t2):  # 沒有描述的頁面（分類頁等）用頁面開頭文字補
            dsc = page_text(t2)[:150]
            if dsc:
                t2 = re.sub(r'<meta name="description"[^>]*>', "", t2)
                t2 = t2.replace("</head>", f'<meta name="description" content="{html.escape(dsc)}"/></head>', 1)
        zh = path.startswith("/zh_tw/")
        other = (path[len("/zh_tw"):] if zh else "/zh_tw" + path)
        generated = 'class="allo2-reports"' in t2
        if generated:
            # 自訂頁（報告、介紹頁）沿用了「觀點與動態」的模板，這裡把描述、hreflang、og:url、結構化資料改成自己的
            m = re.search(r'<div class="allo2-reports">(.*)</main>', t2, re.S)
            text = page_text("<main id=\"main\">" + (m.group(1) if m else "") + "</main>")
            text = re.sub(r"^(市場週報|碳市場掃描)\s+(市場週報|碳市場掃描)\s+", "", text)
            h1 = re.search(r"<h1>(.*?)</h1>", t2, re.S)
            title = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))) if h1 else ""
            desc = re.sub(r"^" + re.escape(title) + r"\s*", "", text)
            desc = re.sub(r"^(市場週報|碳市場掃描)｜\d{4}-\d{2}-\d{2}\s*", "", desc)[:150]
            if path in seo:
                desc = seo[path]["description"]
            t2 = re.sub(r'(<meta (?:name="description"|property="og:description"|name="twitter:description") content=")[^"]*',
                        lambda mm: mm.group(1) + html.escape(desc), t2)
            if 'name="description"' not in t2:
                t2 = t2.replace("</head>", f'<meta name="description" content="{html.escape(desc)}"/></head>', 1)
            t2 = re.sub(r'<link rel="alternate" hreflang="[^"]+" href="[^"]*"\s*/>\s*', "", t2)
            pair = [("zh-TW" if zh else "en", path)]
            if (OUT / other.strip("/") / "index.html").is_file():
                pair.append(("en" if zh else "zh-TW", other))
            t2 = t2.replace("</head>", "".join(f'<link rel="alternate" hreflang="{l}" href="{base}{urllib.parse.quote(h)}"/>' for l, h in pair) + "</head>", 1)
            t2 = re.sub(r'<script type="application/ld\+json"[^>]*>.*?</script>', "", t2, flags=re.S)
            graph = [org_ld(base)]
            d = re.search(r"/reports/\w+/(\d{4}-\d{2}-\d{2})/$", path)
            if d:
                graph.append({"@type": "Article", "@id": url + "#article", "headline": title, "datePublished": d.group(1),
                              "inLanguage": "zh-TW", "mainEntityOfPage": url, "description": desc,
                              "author": {"@id": f"{base}/#organization"}, "publisher": {"@id": f"{base}/#organization"}})
            elif path.strip("/").endswith("faq"):
                qa = []
                st = t2.find('class="allo2-reports"'); main = t2[st:t2.find("</main>", st)]
                for q, a_ in re.findall(r"<h2[^>]*>(.*?)</h2>(.*?)(?=<h2|<p style=\"margin-top:32px|$)", main, re.S):
                    ans = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?(?:a|strong|em|b|code)(?:\s[^>]*)?>", "", a_)))).strip()
                    ans = re.sub(r" ([，。、：；）])", lambda mm: mm.group(1), ans)
                    if ans:
                        qa.append({"@type": "Question", "name": html.unescape(re.sub(r"<[^>]+>", "", q)).strip(),
                                   "acceptedAnswer": {"@type": "Answer", "text": ans}})
                graph.append({"@type": "FAQPage", "@id": url, "url": url, "name": title, "inLanguage": "zh-TW" if zh else "en",
                              "isPartOf": {"@id": f"{base}/#website"}, "mainEntity": qa})
            elif any(path.strip("/").endswith(pg["slug"]) for pg in PAGES if pg["submenu"] == "services"):
                graph.append({"@type": "Service", "@id": url + "#service", "name": title, "description": desc, "url": url,
                              "serviceType": title, "provider": {"@id": f"{base}/#organization"},
                              "inLanguage": "zh-TW" if zh else "en"})
            else:
                graph.append({"@type": "WebPage", "@id": url, "url": url, "name": title, "inLanguage": "zh-TW" if zh else "en",
                              "isPartOf": {"@id": f"{base}/#website"}})
            t2 = t2.replace("</head>", '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False) + "</script></head>", 1)
        else:
            t2 = re.sub(r'(<script type="application/ld\+json"[^>]*>)(.*?)(</script>)',
                        lambda mm: mm.group(1) + fix_rankmath_ld(mm.group(2), base, html.unescape(re.search(r"<title>(.*?)</title>", t2, re.S).group(1)) if "<title>" in t2 else "") + mm.group(3), t2, flags=re.S)
            t2 = re.sub(r'(<link rel="alternate" hreflang="[^"]+" href=")/', lambda mm: mm.group(1) + base + "/", t2)
        t2 = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda mm: mm.group(1) + url, t2)
        if not re.search(r'<link rel="canonical"', t2):
            t2 = t2.replace("</head>", f'<link rel="canonical" href="{url}" />' + "</head>", 1)
        if not re.search(r"<h1[\s>]", t2):  # 沒有 H1 的頁面（例如首頁），用頁面標題補一個只給搜尋引擎與讀屏軟體看的 H1
            ti = re.search(r"<title>(.*?)</title>", t2, re.S)
            if ti:
                t2 = re.sub(r'(<main id="main"[^>]*>)', lambda mm: mm.group(1) + '<h1 style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap">' + ti.group(1) + "</h1>", t2, count=1)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")
            n += 1
    return n


def build_llms(base):
    """llms.txt：給 AI 搜尋看的網站導覽（公司簡介、服務頁、報告），內容取自網站現有文字。"""
    lines = [f"# AllO2 奧森氧國際（{ORG_LEGAL}）", "",
             "> 自然碳匯與碳權顧問：提供碳權顧問服務、自然碳匯專案開發、土地永續評估與熱點風險評估（TNFD「定位」階段）。"
             " AllO2 provides carbon consulting, nature-based carbon project development, land sustainability assessment and hotspot risk assessment.", "",
             "## 主要頁面 / Main pages"]
    for path, name in [("/zh_tw/", "首頁"), ("/zh_tw/about/", "關於 AllO2（公司歷程、團隊、顧問）"),
                       ("/zh_tw/what-we-do/", "服務與專案（顧問服務、碳權開發、熱點風險評估、我們的碳權專案）"),
                       ("/zh_tw/hotspot-risk-assessment/", "熱點風險評估報告"), ("/zh_tw/sustainability-in-action/", "永續實踐"),
                       ("/zh_tw/insights-and-news/", "觀點與動態"), ("/zh_tw/contact-us/", "聯繫我們"),
                       ("/", "Home (English)"), ("/about/", "About AllO2"), ("/what-we-do/", "What We Do"),
                       ("/hotspot-risk-assessment/", "Hotspot Risk Assessment"), ("/contact-us/", "Contact Us")]:
        if (OUT / path.strip("/") / "index.html").is_file() or path == "/":
            lines.append(f"- [{name}]({base}{path})")
    lines += ["", "## 市場情報 / Market intelligence",
              f"- [市場週報（每週碳市場重點）]({base}/zh_tw/reports/weekly/)",
              f"- [碳市場掃描]({base}/zh_tw/reports/scan/)", "", "## 其他 / Optional",
              f"- [網站地圖 Sitemap]({base}/sitemap.xml)"] + [f"- {u}" for u in ORG_SAME_AS]
    (OUT / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


EN_HOME_TITLE = "AllO2 | Carbon Credit Advisory & Nature-Based Carbon Project Development in Asia"


def rename_pages():
    """關於頁 /home-2/ 改成 /about/；品牌名統一成 AllO2；英文首頁標題改成說得出業務的寫法。"""
    for d in (OUT / "home-2", OUT / "zh_tw" / "home-2"):
        if d.exists():
            shutil.move(str(d), str(d.parent / "about"))
    old = "/" + "home-2/"
    for f in list(OUT.rglob("*.html")) + [OUT / "search-index.json"]:
        if not f.exists():
            continue
        t = f.read_text(encoding="utf-8")
        t2 = t.replace(old, "/about/").replace("All O2", "AllO2")
        if f == OUT / "index.html":
            t2 = re.sub(r"<title>[^<]*</title>", f"<title>{EN_HOME_TITLE}</title>", t2, 1)
            t2 = re.sub(r'(<meta (?:property="og:title"|name="twitter:title") content=")[^"]*"',
                        lambda m: m.group(1) + EN_HOME_TITLE + '"', t2)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")


SEO_FILE = ROOT / "content" / "seo.json"
SECTION_P = re.compile(r'<p class="wp-block-paragraph">\s*(<strong>\s*<mark[^>]*>[^<]{4,140}</mark>\s*</strong>)\s*</p>')


def seo_titles():
    import json
    return json.loads(SEO_FILE.read_text(encoding="utf-8"))["titles"] if SEO_FILE.is_file() else {}


def report_seo():
    """週報與掃描的搜尋標題、描述。content/seo.json 有寫的優先；沒寫的新一期，自動用「碳權市場週報 年 第 N 週」和 summary。"""
    out = {}
    for kind, label in (("weekly", "碳權市場週報"), ("scan", "碳市場掃描")):
        for it in load(kind):
            m = re.search(r"(\d{4})\D+?(\d{1,2})", it["title"])
            title = f"{label} {m.group(1)} 第 {int(m.group(2))} 週｜{BRAND}" if m else f'{it["title"]}｜{BRAND}'
            desc = it["summary"]
            if not desc or re.match(r"(涵蓋|掃描)期間", desc):  # 只寫日期的 summary 不當描述
                desc = f'{it["date"]} {label}，整理國際碳市場、碳權標準與各國法規的最新變化。'
            out[f'/zh_tw/reports/{kind}/{it["slug"]}/'] = {"title": title, "description": desc}
    return {**out, **seo_titles()}


# 週報與掃描文末的延伸閱讀（網站既有文章）
READ_MORE = [("what-are-carbon-credits-really-sellingunderstanding-carbon-credit-types-and-market-trends", "碳信用到底在「賣」什麼？看懂碳信用類型的差異與市場趨勢"),
             ("who-ensures-carbon-credit-quality-a-practical-guide-to-independent-crediting-programmes-in-the-voluntary-carbon-market", "碳信用的品質誰來把關？看懂「獨立碳信用標準」"),
             ("unlocking-the-vcm-maze-an-overview-of-key-players-and-mechanisms-in-the-voluntary-carbon-market", "解鎖 VCM 迷宮：自願性碳市場的關鍵參與者與機制")]
RELATED = '<div class="elementor-element elementor-element-058d78a '  # 文章頁「你可能也喜歡」區塊


def service_box(zh):
    """文章、週報與掃描文末的服務連結。"""
    p = "/zh_tw" if zh else ""

    def a(href, name):
        return f'<a href="{p}{href}" style="color:#0b6fa8;text-decoration:underline">{name}</a>'
    s = [a("/what-we-do/#Consulting-Services", "顧問服務" if zh else "consulting services"),
         a("/what-we-do/#Project-Development", "碳權開發" if zh else "carbon project development"),
         a("/hotspot-risk-assessment/", "熱點風險評估" if zh else "hotspot risk assessment")]
    text = (f"想進一步了解碳權規劃或自然碳匯專案？AllO2 奧森氧國際提供{s[0]}、{s[1]}與{s[2]}。" if zh else
            f"Exploring carbon credits or nature-based carbon projects? AllO2 offers {s[0]}, {s[1]} and {s[2]}.")
    return ('<div class="allo2-cta" style="max-width:1140px;width:calc(100% - 40px);box-sizing:border-box;margin:32px auto;padding:24px 28px;'
            'background:#f1f7fb;border-radius:16px;font-size:17px;line-height:1.8;color:#333">'
            f'<p style="margin:0 0 16px">{text}</p><a href="{p}/contact-us/" style="display:inline-block;padding:8px 26px;'
            f'border-radius:24px;background:#0b5ea8;color:#fff;font-weight:600;text-decoration:none">{"聯繫我們" if zh else "Contact Us"}</a></div>')


def fix_articles():
    """2026-12-29 搜尋曝光下滑後的改善：文章標題與描述（content/seo.json）、段落標題改用 H2、空白影片頁不收錄。"""
    for path, seo in report_seo().items():
        f = OUT / path.strip("/") / "index.html"
        if not f.is_file():
            raise SystemExit(f"content/seo.json 找不到頁面：{path}")
        t = f.read_text(encoding="utf-8")
        title, desc = (html.escape(seo[k], quote=True) for k in ("title", "description"))
        t = re.sub(r"<title>.*?</title>", lambda m: f"<title>{title}</title>", t, count=1, flags=re.S)
        t = re.sub(r'(<meta (?:property="og:title"|name="twitter:title") content=")[^"]*"', lambda m: m.group(1) + title + '"', t)
        t = re.sub(r'(<meta (?:name="description"|property="og:description"|name="twitter:description") content=")[^"]*"',
                   lambda m: m.group(1) + desc + '"', t)
        if 'name="description"' not in t:
            t = t.replace("</head>", f'<meta name="description" content="{desc}"/></head>', 1)
        f.write_text(t, encoding="utf-8")
    for f in OUT.rglob("index.html"):
        t = f.read_text(encoding="utf-8")
        t2 = t.replace("”?Understanding", "”? Understanding")
        # 文章的段落標題原本只是粗體字，改成 H2，外觀維持不變
        t2 = SECTION_P.sub(lambda m: '<h2 class="wp-block-paragraph" style="font:inherit;color:inherit;letter-spacing:inherit;'
                                     f'text-transform:none;margin:0 0 20px">{m.group(1)}</h2>', t2)
        # 沒有標題的影片頁只有一支重複的影片，頁面保留、不讓搜尋引擎收錄
        # 影片分類頁列出的其實是文章，和「觀點與動態」重複，也不收錄
        parts = f.relative_to(OUT).parts
        if "film" in parts and (re.search(r"<title>\s*-[^<]*</title>", t2) or "category" in parts):
            t2 = re.sub(r'<meta name="robots"[^>]*>', "", t2)
            t2 = t2.replace("<head>", '<head><meta name="robots" content="noindex, follow">', 1)
        if '"BlogPosting"' in t2:
            if t2.count(RELATED) != 1:
                raise SystemExit(f"文章找不到放服務連結的位置：{f}")
            t2 = t2.replace(RELATED, service_box("zh_tw" in parts) + RELATED, 1)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")


def redirect_stubs(base):
    """舊網址 /home-2/ 留一頁自動轉到 /about/，外部舊連結和搜尋結果不會變 404。"""
    nf = OUT / "404.html"
    nf.write_text(nf.read_text(encoding="utf-8").replace("/" + "home-2/", "/about/").replace("All O2", "AllO2"), encoding="utf-8")
    # /faq/：2026-12-08 使用者決定拿掉常見問題頁（不要自問自答的形式），舊網址轉到關於頁
    for old, new in (("home-2", "/about/"), ("zh_tw/home-2", "/zh_tw/about/"), ("faq", "/about/"), ("zh_tw/faq", "/zh_tw/about/")):
        stub = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Redirecting…</title>'
                f'<link rel="canonical" href="{base}{new}">'
                f'<meta http-equiv="refresh" content="0; url={new}">'
                f'<script>location.replace("{new}"+location.hash)</script></head>'
                f'<body><a href="{new}">{base}{new}</a></body></html>')
        write(OUT / old / "index.html", stub)


def page_lastmod(path):
    """2026-12-10：sitemap 每頁加上最後修改日（取自該頁原始檔的 git 紀錄），讓 Google 知道哪些頁面更新了、優先重新抓取。"""
    import subprocess
    rel = path.strip("/")
    zh = rel.startswith("zh_tw")
    bare = rel[len("zh_tw"):].strip("/") if zh else rel
    srcs = [(SITE / (rel.replace("about", "home-2", 1) if bare == "about" else rel) / "index.html")]
    if bare:
        srcs.append(ROOT / "content" / "pages" / bare.split("/")[0])
    if bare.startswith("reports"):
        srcs.append(CONTENT / bare[len("reports"):].strip("/") if bare != "reports" else CONTENT)
    if path in seo_titles():
        srcs.append(SEO_FILE)
    srcs = [str(x) for x in srcs if x.exists()]
    if not srcs:
        return ""
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--"] + srcs, cwd=ROOT,
                             capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return out if re.match(r"^\d{4}-\d{2}-\d{2}$", out) else ""


def build_seo(template):
    """sitemap.xml、robots.txt、404 頁、絕對網址的 canonical；測試站全站 noindex，避免和正式站重複收錄。"""
    base = site_url()
    test = "clouding-media" in base
    rename_pages()
    fix_articles()
    build_meta(base)
    build_llms(base)
    urls = []
    for f in sorted(OUT.rglob("index.html")):
        rel = f.parent.relative_to(OUT).as_posix()
        path = "/" if rel == "." else f"/{rel}/"
        if re.match(r"^/(zh_tw/)?(search|author)/", path) or path.startswith("/wp-content/"):
            continue
        t = f.read_text(encoding="utf-8")
        t2 = re.sub(r'(<link rel="canonical" href=")/', lambda m: m.group(1) + base + "/", t)
        own = base + urllib.parse.quote(path)
        # 2026-12-10：canonical 的百分比編碼統一成大寫，和 sitemap 一致
        t2 = re.sub(r'(<link rel="canonical" href=")([^"]*)"',
                    lambda m: m.group(1) + (own if urllib.parse.unquote(m.group(2)) == urllib.parse.unquote(own) else m.group(2)) + '"', t2)
        if test and 'name="robots" content="noindex' not in t2:
            t2 = t2.replace("<head>", '<head><meta name="robots" content="noindex, nofollow">', 1)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")
        # 2026-12-10：canonical 指向別頁的（日期彙整頁、/Insights/、/SDGs/ 等舊網址）不列入 sitemap，
        # 否則 Search Console 會回報「替代頁面（有適當的標準標記）」
        cm = re.search(r'<link rel="canonical" href="([^"]*)"', t2)
        if cm and urllib.parse.unquote(cm.group(1)) != urllib.parse.unquote(own):
            continue
        if re.search(r'<meta name="robots" content="[^"]*noindex', t2):
            continue
        m = re.search(r"/reports/\w+/(\d{4}-\d{2}-\d{2})/$", path)
        d = m.group(1) if m else page_lastmod(path)
        lastmod = f"<lastmod>{d}</lastmod>" if d else ""
        urls.append(f"<url><loc>{base}{urllib.parse.quote(path)}</loc>{lastmod}</url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(urls) + "\n</urlset>\n")
    (OUT / "sitemap.xml").write_text(xml, encoding="utf-8")
    # 舊 WordPress（Yoast）在 Search Console 提交過的 sitemap 網址，換站後不要變 404
    index = ('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
             f"<sitemap><loc>{base}/sitemap.xml</loc></sitemap>\n</sitemapindex>\n")
    for name in ("sitemap_index.xml", "wp-sitemap.xml"):
        (OUT / name).write_text(index, encoding="utf-8")
    for name in ("post-sitemap.xml", "page-sitemap.xml", "category-sitemap.xml", "film-sitemap.xml"):
        (OUT / name).write_text(xml, encoding="utf-8")
    robots = ("User-agent: *\nDisallow: /\n" if test else
              f"User-agent: *\nAllow: /\nDisallow: /search/\nDisallow: /zh_tw/search/\n\nSitemap: {base}/sitemap.xml\n")
    (OUT / "robots.txt").write_text(robots, encoding="utf-8")
    nf = page(template, "找不到這個頁面",
              '<h1>找不到這個頁面 / Page not found</h1><p>網址可能已經變更。請回<a href="/zh_tw/">首頁</a>，或用<a href="/zh_tw/search/">站內搜尋</a>。</p>'
              '<p>This page may have moved. Go to the <a href="/">home page</a> or <a href="/search/">search</a>.</p>')
    write(OUT / "404.html", nf.replace("<head>", '<head><meta name="robots" content="noindex">', 1))
    redirect_stubs(base)
    return len(urls)


def main():
    if OUT.exists():  # 只清內容、保留資料夾本身（預覽伺服器可能正開著它）
        for p in OUT.iterdir():
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)

    def copy(src, dst):
        try:
            shutil.copy2(src, dst)
        except PermissionError:  # 本機預覽正在播放的影片等被鎖住的檔案：內容沒變就略過
            if Path(dst).stat().st_size != Path(src).stat().st_size:
                raise
    shutil.copytree(SITE, OUT, dirs_exist_ok=True, copy_function=copy)
    template = TEMPLATE.read_text(encoding="utf-8")
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists"])

    hub = ["<h1>市場情報</h1>", '<p class="meta">碳市場與國際法規的公開資訊整理，每週更新。</p>']
    for kind, label in KINDS.items():
        items = load(kind)
        lis = []
        for it in items:
            md.reset()
            body = link_sources(md.convert(it["body"]))
            if kind == "weekly":
                body = collapse_sections(body)
            url = f"/zh_tw/reports/{kind}/{it['slug']}/"
            # 附件（例如 .docx）一起複製
            for extra in it["dir"].iterdir():
                if extra.name != "index.md" and extra.is_file():
                    dst = OUT / url.strip("/") / extra.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(extra, dst)
            inner = (f'{tabs()}<h1>{html.escape(it["title"])}</h1><p class="meta">{label}｜{it["date"]}</p>{body}'
                     '<h2>延伸閱讀</h2><ul>' + "".join(f'<li><a href="/zh_tw/{s}/">{html.escape(n)}</a></li>' for s, n in READ_MORE) + "</ul>"
                     + service_box(True) +
                     f'<p><a href="/zh_tw/reports/{kind}/">← 回{label}列表</a></p>')
            write(OUT / url.strip("/") / "index.html", page(template, it["title"], inner))
            lis.append(f'<li><a href="{url}">{html.escape(it["title"])}</a><div class="meta">{it["date"]}</div>'
                       f'<div class="summary">{html.escape(it["summary"])}</div></li>')
        empty = "<p>尚無內容，敬請期待。</p>"
        listing = f'{tabs()}<h1>{label}</h1><ul class="list">{"".join(lis) or empty}</ul>'
        write(OUT / "zh_tw" / "reports" / kind / "index.html", page(template, label, listing))
        hub.append(f'<h2><a href="/zh_tw/reports/{kind}/">{label}</a></h2>'
                   f'<ul class="list">{"".join(lis[:3]) or empty}</ul>')
    write(OUT / "zh_tw" / "reports" / "index.html", page(template, "市場情報", "".join(hub)))
    for pg in PAGES:
        md.reset()
        inner = (f'<h1>{html.escape(pg["title"])}</h1>{md.convert(pg["body"])}'
                 '<p style="margin-top:32px"><a href="/zh_tw/contact-us/" style="display:inline-block;padding:10px 28px;'
                 'border-radius:24px;background:#0b5ea8;color:#fff;font-weight:600">聯繫我們</a></p>')
        write(OUT / "zh_tw" / pg["slug"] / "index.html", page(template, pg["title"], inner))
        if pg["en"]:
            md.reset()
            en_tpl = (SITE / "category" / "insights" / "index.html").read_text(encoding="utf-8")
            inner = (f'<h1>{html.escape(pg["en"]["title"])}</h1>{md.convert(pg["en"]["body"])}'
                     '<p style="margin-top:32px"><a href="/contact-us/" style="display:inline-block;padding:10px 28px;'
                     'border-radius:24px;background:#0b5ea8;color:#fff;font-weight:600">Contact Us</a></p>')
            en = page(en_tpl, pg["en"]["title"], inner).replace(f"｜{BRAND}</title>", " - All O2</title>")
            write(OUT / pg["slug"] / "index.html", en)

    n = 0
    wpjson = re.compile(r'<link rel=["\'](?:alternate|https://api\.w\.org/|EditURI)["\'][^>]*(?:wp-json|xmlrpc|api\.w\.org)[^>]*>\s*')
    for f in OUT.rglob("index.html"):
        t = f.read_text(encoding="utf-8")
        t2 = wpjson.sub("", t)  # 靜態站沒有 WordPress 後台介面，拿掉指向它的連結
        if f.parent.name == "home-2":  # 關於頁加回團隊區塊
            lang = "zh" if "zh_tw" in f.parts else "en"
            t2 = add_milestones(add_team(t2, lang), lang)
        if f.parent.name == "what-we-do":  # 服務與專案頁加「熱點風險評估」段落
            t2 = add_hotspot_section(t2, "zh" if "zh_tw" in f.parts else "en")
        if "zh_tw" in f.parts:
            t2 = add_menu(t2)
            # 自動翻譯（GTranslate）：原站在中文頁也把原文設成英文，Google 因此不翻中文內容。中文頁改成以繁中為原文。
            t2 = t2.replace('{"default_language":"en","languages":["zh-CN","en",',
                            '{"default_language":"zh-TW","languages":["zh-TW","zh-CN","en",')
        else:
            t2 = add_footer(add_submenu_en(t2), zh=False)
        if t2 != t:
            f.write_text(t2, encoding="utf-8")
            n += 1
    k = build_search(template, (SITE / "category" / "insights" / "index.html").read_text(encoding="utf-8"))
    for f in OUT.rglob("index.html"):
        t = f.read_text(encoding="utf-8")
        if 'id="allo2-search"' not in t and "</body>" in t:
            t = protect_brand(t)
            f.write_text(t.replace("</body>", SEARCH_JS + FORM_JS + "</body>", 1), encoding="utf-8")
    s = build_seo(template)
    print(f"完成：選單更新 {n} 頁，搜尋索引 {k} 頁，sitemap {s} 頁（{site_url()}）")


if __name__ == "__main__":
    main()
