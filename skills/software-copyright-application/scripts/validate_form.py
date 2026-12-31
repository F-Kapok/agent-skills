"""Check the length of two Chinese software copyright application fields."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import BadZipFile, ZipFile


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
MAIN_LABEL = "软件的主要功能"
FEATURES_LABEL = "软件的技术特点"
MAIN_MIN = 500
FEATURES_MAX = 100
HAN = re.compile(r"[\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f\U00030000-\U000323af]")
FORMATTING_CHARACTERS = str.maketrans("", "", "\ufeff\u200b\u200c\u200d\u2060")
LABELS = {
    MAIN_LABEL: MAIN_LABEL,
    "软件主要功能": MAIN_LABEL,
    "主要功能": MAIN_LABEL,
    FEATURES_LABEL: FEATURES_LABEL,
    "软件技术特点": FEATURES_LABEL,
    "技术特点": FEATURES_LABEL,
}


def canonical_label(value: str) -> str | None:
    return LABELS.get(re.sub(r"\s+", "", value.translate(FORMATTING_CHARACTERS)).rstrip(":："))


def cell_value(cell: ET.Element) -> str:
    text_tag = f"{{{WORD_NS['w']}}}t"
    tab_tag = f"{{{WORD_NS['w']}}}tab"
    break_tags = {f"{{{WORD_NS['w']}}}br", f"{{{WORD_NS['w']}}}cr"}
    paragraphs = []
    for paragraph in cell.findall("w:p", WORD_NS):
        fragments = []
        for element in paragraph.iter():
            if element.tag == text_tag:
                fragments.append(element.text or "")
            elif element.tag == tab_tag:
                fragments.append("\t")
            elif element.tag in break_tags:
                fragments.append("\n")
        paragraphs.append("".join(fragments))
    return "\n".join(paragraphs)


def word_fields(path: Path) -> list[tuple[str, str]]:
    with ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    fields = []
    for row in root.findall(".//w:tr", WORD_NS):
        cells = [cell_value(cell) for cell in row.findall("w:tc", WORD_NS)]
        fields.extend((label, value) for label, value in zip(cells, cells[1:]))
    return fields


def load_fields(path: Path) -> dict[str, str]:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        entries = word_fields(path)
    elif suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("JSON 须为包含两个申请表字段的对象")
        entries = data.items()
    else:
        raise ValueError("请输入 .docx 或 .json 文件")

    fields: dict[str, str] = {}
    for raw_label, value in entries:
        label = canonical_label(raw_label)
        if label is None:
            continue
        if label in fields:
            raise ValueError(f"字段重复：{label}")
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"字段内容为空或不是文本：{label}")
        fields[label] = value.translate(FORMATTING_CHARACTERS)

    for label in (MAIN_LABEL, FEATURES_LABEL):
        if label not in fields:
            raise ValueError(f"未找到字段：{label}。其他版式可将最终字段值提取为 JSON")
    return fields


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forms", type=Path, nargs="+", help="申请表 Word 或两个字段组成的 UTF-8 JSON")
    args = parser.parse_args()
    all_passed = True
    for form in args.forms:
        try:
            fields = load_fields(form)
            main_count = len(HAN.findall(fields[MAIN_LABEL]))
            features_count = len(fields[FEATURES_LABEL])
            passed = main_count >= MAIN_MIN and features_count <= FEATURES_MAX
            status = "通过" if passed else "未通过"
            print(
                f"{form} | {MAIN_LABEL} {main_count} 字（至少 {MAIN_MIN}）"
                f" | {FEATURES_LABEL} {features_count} 字符（最多 {FEATURES_MAX}）| {status}"
            )
            all_passed = all_passed and passed
        except (OSError, ValueError, KeyError, ET.ParseError, BadZipFile) as error:
            print(f"{form} | 校验失败 | {error}", file=sys.stderr)
            all_passed = False
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
