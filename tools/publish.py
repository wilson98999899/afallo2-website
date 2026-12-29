#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把排程任務產出的「公開版」報告同步到 afallo2.com。

用法（在 afallo2-site 程式庫根目錄執行）：

    python tools/publish.py weekly <公開版.md> --attach 週報.docx
    python tools/publish.py scan   <公開版.md>
    python tools/publish.py blog   <文章.md> --attach 圖卡.png

選項：
    --title  標題（預設取 .md 第一個 # 標題）
    --date   日期 YYYY-MM-DD（預設今天，台北時間）
    --dry-run  只檢查與寫檔，不提交也不推送

流程：
1. 讀取禁止發佈清單，比對全文（含附件 .docx 的文字）。
   清單來源依序為：--blocklist 指定的檔案、~/.afallo2/blocklist.txt；
   市場週報與碳市場掃描另加 ~/.afallo2/blocklist_reports.txt。
   清單一行一個關鍵字，# 開頭為註解。清單只放在本機，
   絕不放進這個公開程式庫或 GitHub 的任何設定。
2. 有命中：整段刪除。含有清單字詞的段落、條列項目、表格列一律刪掉，
   標題含有字詞則整則不發佈。.docx 附件含有字詞就不附上。
   刪除後若沒有剩下內容，整則不發佈。
3. 刪除後再檢查一次，確定沒有任何字詞，才提交並推送到目前所在的分支
   （本機設有 prod 時推到 prod，也就是正式站 afallo2-website 的 allo2-static），
   網站約 2 分鐘後更新。
4. 找不到清單：不發佈，結束碼為 2，避免漏網。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TPE = timezone(timedelta(hours=8))

KINDS = {
    "weekly": ("content/reports/weekly", "市場週報"),
    "scan":   ("content/reports/scan",   "碳市場掃描"),
}


def load_blocklist(path_arg):
    text = None
    for p in [path_arg, Path.home() / ".afallo2" / "blocklist.txt"]:
        if p and Path(p).expanduser().is_file():
            text = Path(p).expanduser().read_text(encoding="utf-8")
            break
    if text is None:
        return None
    words = []
    for line in re.split(r"[\n,]", text):
        w = line.strip()
        if w and not w.startswith("#"):
            words.append(w)
    return words


def docx_text(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)  # 每段一行，檢查時才能列出段落位置
        return re.sub(r"<[^>]+>", "", xml)
    except Exception:
        return ""


# 公司正式名稱，經 wilson 確認可公開顯示，比對前先移除
EXEMPT = ["奧森氧整合科技"]


def find_hits(text, words):
    for e in EXEMPT:
        text = text.replace(e, "")
    low = text.lower()
    return sorted({w for w in words if w.lower() in low})


def redact(body, words):
    """刪除含有清單字詞的段落、條列項目或表格列。回傳 (新內文, 刪除數)。"""
    out, removed = [], 0
    for block in re.split(r"(\n\s*\n)", body):
        if not find_hits(block, words):
            out.append(block)
            continue
        lines = block.split("\n")
        if all(re.match(r"^\s*([-*+]|\d+[.)]|\|)", l) or not l.strip() for l in lines):
            # 條列或表格：只刪命中的那幾行
            kept = [l for l in lines if not find_hits(l, words)]
            removed += len(lines) - len(kept)
            out.append("\n".join(kept))
        else:
            removed += 1
    text = "".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text, removed


def split_front_matter(md):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", md, re.S)
    if m:
        return m.group(1), m.group(2)
    return "", md


def yaml_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def first_heading(body):
    m = re.search(r"^#\s+(.+)$", body, re.M)
    return m.group(1).strip() if m else None


def summarize(body, n=80):
    for para in re.split(r"\n\s*\n", body):
        t = para.strip()
        if not t or t.startswith(("#", "|", "!", "-", "*", ">")):
            continue
        t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
        t = re.sub(r"[*_`]", "", t).replace("\n", " ")
        return t[:n] + ("…" if len(t) > n else "")
    return ""


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


# 2026-12-07 wilson：「內文未讀」這類內部工作註記不宜出現在網站上，發佈前一律改成對外寫法。
EXTERNAL_WORDING = [
    (r"[（(]僅標題或摘要[，,、]?內文未讀[）)]", ""),
    (r"[（(]僅標題[，,、]?內文未讀[）)]", ""),
    (r"[（(]付費內文未讀[）)]", ""),
    (r"[（(]僅標題或摘要[）)]", ""),
    (r"[（(]僅標題[）)]", ""),
    (r"[（(]僅二手[，,、]?原文未讀[）)]", "（二手來源）"),
    (r"[（(]原文未讀[）)]", ""),
    (r"公開可見的標題與導言", "報導標題"),
    (r"的標題與導言(?=[：:])", "報導標題"),
    (r"官方頁面只提供概要，條文修正細節未讀。", "官方頁面僅提供概要，條文修正細節以官方文件為準。"),
    (r"僅讀到諮詢列表的標題與日期，文件內文未讀；列表頁的方法學編號與既往諮詢有重複，編號對應待確認。", "方法學編號與內容以官方諮詢文件為準。"),
    (r"條款未讀，不列入", "條款未公開，不列入"),
    (r"官網本期無法讀取，狀態未能確認。", "本期無可引用的公開更新。"),
    (r"屬付費內容，未取得。", "屬付費內容，本報未收錄。"),
]
INTERNAL_LEFT = re.compile(r"未讀|未能確認|待確認|無法讀取|無法存取")

# 2026-12-15 wilson：週報帶著「（原文未寫單位）（譯自原文）（依媒體報導）（僅摘要）**NA**」
# 這類內部研究筆記用語上了正式站。以後命中任何一條就拒絕發佈並列出行號，
# 不自動刪除，因為需要人改寫成對外新聞摘要語氣。
EDITORIAL_NOTES = [
    (r"[（(][^（）()]*(原文|譯自|未寫|未註明|未載明|未標|待查|待補|待確認|未確認|查無|不確定|僅摘要|僅見|僅讀|只讀|付費|二手|媒體報導|公開報導|媒體摘要|推算|為準|上期已列|補登|TODO|編按|備註)[^（）()]*[）)]", "括號內的編輯／翻譯／來源可信度註記"),
    (r"\*\*NA\*\*|\|\s*NA\s*\||\bTBD\b|\bTODO\b|XX", "NA／TODO 等內部標記"),
    (r"本期未發現|本期無新公開|本期沒有新的公開|未取得|尚未取得|本報推算|此為本報|兩者並列|說法並列|本報不作判斷|以[^，。；\n]{0,15}為準|較穩妥|未及收錄|於本期補登|需另行查證|本期無可引用|報導未說明|摘要未揭露|未經[^，。]{0,10}核對", "交代查證過程或資料缺漏的句子"),
    (r"(?i)qcintel|Quantum Commodity", "引用 qcintel（付費來源，不得在網站引用）"),
    (r"^\s*\d+\.\s*資料來源：", "資料來源清單每筆前多餘的「資料來源：」"),
    # 2026-12-28 wilson：12-21 週報「數量與價格未公開」這類缺漏說明不宜出現在對外內容，整句刪掉或改寫。
    (r"未公開|未提供|未揭露|尚未公布|未公布|未說明|請參閱|官方未作|沒有提出|未提出", "缺漏說明（未公開、未提供、尚未公布等）"),
]


def editorial_hits(text):
    """回傳 [(行號, 說明, 該行前 60 字)]，供 make_draft 與 publish 共用。"""
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        for pat, why in EDITORIAL_NOTES:
            if re.search(pat, line):
                hits.append((i, why, line.strip()[:60]))
    return hits


def external_wording(text):
    for pat, rep in EXTERNAL_WORDING:
        text = re.sub(pat, rep, text)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=KINDS)
    ap.add_argument("source")
    ap.add_argument("--title")
    ap.add_argument("--date")
    ap.add_argument("--attach", action="append", default=[])
    ap.add_argument("--blocklist")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    src = Path(a.source).expanduser()
    md = src.read_text(encoding="utf-8")
    fm, body = split_front_matter(md)
    date = a.date or datetime.now(TPE).strftime("%Y-%m-%d")
    folder, label = KINDS[a.kind]

    title = a.title or first_heading(body) or f"{label} {date}"
    # 標題已放進 front matter，移除內文中重複的第一個 # 標題
    body = re.sub(r"^#\s+.+\n+", "", body.lstrip(), count=1)

    # 1. 禁止發佈清單：命中的內容整段刪除
    words = load_blocklist(a.blocklist)
    if words is not None and a.kind in ("weekly", "scan"):
        # 報告類另加一份清單：擋「我方／我們／AllO2」等和公司有關的寫法
        extra = Path.home() / ".afallo2" / "blocklist_reports.txt"
        if not extra.is_file():
            print("找不到報告類禁止發佈清單 blocklist_reports.txt，不發佈。")
            return 2
        words += load_blocklist(str(extra))
    if words is None:
        print("找不到禁止發佈清單，不發佈。")
        return 2
    if find_hits(title, words):
        print("標題含有禁止發佈字詞，整則不發佈。")
        return 2
    body, removed = redact(body, words)
    if a.kind in ("weekly", "scan"):
        body = external_wording(body)
        left = sorted(set(INTERNAL_LEFT.findall(body)))
        if left:
            print(f"內文仍有內部工作用語（{'、'.join(left)}），請改寫後再發佈。")
            return 2
        notes = editorial_hits(body)
        if notes:
            print(f"內文仍有 {len(notes)} 處編輯註記或內部筆記用語，不發佈。請改寫後再發佈：")
            for n, why, txt in notes:
                print(f"  第 {n} 行（{why}）：{txt}")
            return 2
    for att in a.attach:
        if a.kind in ("weekly", "scan") and att.lower().endswith(".docx"):
            notes = editorial_hits(docx_text(att))
            if notes:
                print(f"附件 {Path(att).name} 仍有 {len(notes)} 處編輯註記，不發佈。請先產生公開版 Word 檔：")
                for n, why, txt in notes[:30]:
                    print(f"  第 {n} 段（{why}）：{txt}")
                return 2
    attaches = []
    for att in a.attach:
        if att.lower().endswith(".docx") and find_hits(docx_text(att), words):
            print(f"附件 {Path(att).name} 含有禁止發佈字詞，不附上。")
            removed += 1
            continue
        attaches.append(att)
    a.attach = attaches
    if find_hits(body, words):
        print("刪除後仍有禁止發佈字詞，不發佈。")
        return 2
    if not summarize(body, 1) and not re.search(r"\S", re.sub(r"^#.*$", "", body, flags=re.M)):
        print("刪除後沒有剩下內容，不發佈。")
        return 2
    if removed:
        print(f"已刪除 {removed} 段含禁止發佈字詞的內容。")

    # 2. 寫入頁面
    slug = date if a.kind != "blog" else f"{date}-{re.sub(r'[^0-9A-Za-z一-鿿]+', '-', title).strip('-')[:40]}"
    page_dir = ROOT / folder / slug
    page_dir.mkdir(parents=True, exist_ok=True)
    lines = ["---", f"title: {yaml_str(title)}", f"date: {date}",
             f"summary: {yaml_str(summarize(body))}"]
    if fm.strip():
        keep = [l for l in fm.splitlines()
                if not re.match(r"^(title|date|summary):", l)]
        lines += keep
    lines.append("---")
    for att in a.attach:
        p = Path(att).expanduser()
        ext = p.suffix.lower()
        if ext in (".png", ".jpg", ".jpeg", ".webp"):
            shutil.copy(p, page_dir / f"featured{ext}")
        else:
            shutil.copy(p, page_dir / p.name)
            body += f"\n\n[下載 {p.name}]({p.name})\n"
    (page_dir / "index.md").write_text("\n".join(lines) + "\n\n" + body.strip() + "\n",
                                       encoding="utf-8")
    rel = page_dir.relative_to(ROOT)
    print(f"已寫入 {rel}")

    if a.dry_run:
        print("（試跑，不提交）")
        return 0

    # 3. 提交並推送
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    # 2026-12-10：clouding-media.com 已換回自己的網站，報告只發到正式站 afallo2.com。
    # 本機設有 prod（afallo2-website）就只推 prod，不再推 origin（clouding-media-site），避免蓋掉測試站。
    remote = "prod" if git("remote", "get-url", "prod", check=False).returncode == 0 else "origin"
    git("fetch", remote, branch)
    git("add", str(rel))
    msg = f"{label}：{date}"
    git("-c", "user.name=wilson98999899",
        "-c", "user.email=280741823+wilson98999899@users.noreply.github.com",
        "commit", "-m", msg)
    r = git("pull", "--rebase", remote, branch, check=False)
    if r.returncode != 0:
        print(r.stderr)
        return 1
    git("push", remote, f"HEAD:{branch}")
    print(f"已推送到 {remote}/{branch}，網站約 2 分鐘後更新。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
