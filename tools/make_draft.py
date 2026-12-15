#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把排程任務的產出整理成「待發佈草稿」，等人看過說「發」才用 publish.py 上架。

用法：
    python tools/make_draft.py weekly <市場資訊週報.md> [--docx <週報.docx>]
    python tools/make_draft.py scan   <公開版摘要.md>

- weekly：從內部附錄分隔線（含「內部附錄」字樣的標題，或「## 5.」）之前截斷，只留第一～四章與資料來源。
- scan：排程任務已寫好公開版摘要，這裡只做檢查與搬移。
- 兩者都會用禁止發佈清單試跑一次，把會被刪掉的段落列在草稿旁的「_檢查結果.txt」。
- 草稿放在 E:\\afallo2.com網站自動更新\\待發佈\\<日期>_<類別>\\，這支程式不提交、不推送。
"""
import argparse
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish  # noqa: E402

TPE = timezone(timedelta(hours=8))
DRAFTS = Path(r"E:\afallo2.com網站自動更新\待發佈")
LABEL = {"weekly": "市場週報", "scan": "碳市場掃描"}


def cut_internal(md):
    lines = md.splitlines()
    for i, l in enumerate(lines):
        if re.match(r"^#{1,3}\s", l) and ("內部附錄" in l or re.match(r"^##\s*5[.．、\s]", l)):
            kept = "\n".join(lines[:i]).rstrip()
            kept = re.sub(r"\n-{3,}\s*$", "", kept).rstrip()
            return kept + "\n"
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=LABEL)
    ap.add_argument("source")
    ap.add_argument("--docx")
    a = ap.parse_args()

    src = Path(a.source)
    md = src.read_text(encoding="utf-8")
    if a.kind == "weekly":
        md = cut_internal(md)
    md = publish.external_wording(md)

    date = datetime.now(TPE).strftime("%Y-%m-%d")
    out = DRAFTS / f"{date}_{LABEL[a.kind]}"
    out.mkdir(parents=True, exist_ok=True)
    draft = out / f"{src.stem}_公開版.md"
    draft.write_text(md, encoding="utf-8")
    if a.docx:
        shutil.copy(a.docx, out / Path(a.docx).name)

    report = [f"來源：{src}", f"草稿：{draft}", ""]
    words = publish.load_blocklist(None)
    extra = Path.home() / ".afallo2" / "blocklist_reports.txt"
    if words is not None and extra.is_file():
        words += publish.load_blocklist(str(extra))
    if words is None:
        report.append("⚠ 找不到禁止發佈清單，正式發佈時會被拒絕。")
    else:
        _, body = publish.split_front_matter(md)
        hits = []
        for block in re.split(r"\n\s*\n", body):
            h = publish.find_hits(block, words)
            if h:
                hits.append(f"- 會被刪除（命中 {len(h)} 個字詞）：{block.strip()[:60]}…")
        report.append(f"禁止發佈清單試跑：{len(hits)} 段會被刪除")
        report += hits
    left = sorted(set(publish.INTERNAL_LEFT.findall(md)))
    if left:
        report.append(f"⚠ 仍有內部工作用語（{'、'.join(left)}），發佈會被擋下，請先改寫。")
    notes = publish.editorial_hits(md)
    if notes:
        report.append(f"⚠ 編輯註記／內部筆記用語 {len(notes)} 處，發佈會被擋下，請改寫成對外新聞摘要語氣：")
        report += [f"- 第 {n} 行（{why}）：{txt}" for n, why, txt in notes]
    if a.docx:
        dnotes = publish.editorial_hits(publish.docx_text(a.docx))
        if dnotes:
            report.append(f"⚠ Word 檔仍有 {len(dnotes)} 處編輯註記，不能直接當附件，需另產公開版 Word。")
    if "內部" in md or "機密" in md:
        report.append("⚠ 草稿仍含「內部」或「機密」字樣，請人工確認。")
    (out / "_檢查結果.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
