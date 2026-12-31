"""Read an ordered source manifest and prepare pagination for ordinary deposit."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


LINES_PER_PAGE = 50
BOUNDARY_PAGES = 30


def gather_sources(manifest_path: Path, output_path: Path) -> tuple[list[dict], list[dict]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    repositories = manifest["repositories"]
    if not isinstance(repositories, list) or not repositories:
        raise ValueError("repositories 须为非空数组")

    file_statistics = []
    source_lines = []
    seen_files: set[Path] = set()
    seen_labels: set[str] = set()
    for repo in repositories:
        label = repo["label"]
        root = (manifest_path.parent / repo["root"]).resolve()
        encoding = repo.get("encoding", "utf-8-sig")
        ordered_files = repo["files"]
        if not isinstance(label, str) or not label.strip() or label in seen_labels:
            raise ValueError("每个仓库条目须有非空且唯一的 label")
        seen_labels.add(label)
        if not isinstance(ordered_files, list) or not ordered_files:
            raise ValueError(f"{label} 的 files 须为非空数组")

        for filename in ordered_files:
            relative = Path(filename)
            source_path = (root / relative).resolve()
            if relative.is_absolute() or not source_path.is_relative_to(root):
                raise ValueError(f"文件路径须位于仓库根目录下：{label}/{relative.as_posix()}")
            if source_path in seen_files:
                raise ValueError(f"源码清单重复引用文件：{label}/{relative.as_posix()}")
            if source_path == output_path:
                raise ValueError(f"输出不能覆盖清单中的源码：{source_path}")
            seen_files.add(source_path)

            raw = source_path.read_bytes()
            file_lines = raw.decode(encoding).splitlines()
            relative_name = relative.as_posix()
            nonblank_count = 0
            for line_number, text in enumerate(file_lines, 1):
                if not text.strip():
                    continue
                source_lines.append({
                    "repository": label,
                    "file": relative_name,
                    "line": line_number,
                    "text": text.rstrip().expandtabs(4),
                })
                nonblank_count += 1
            file_statistics.append({
                "repository": label,
                "file": relative_name,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "physical_lines": len(file_lines),
                "nonblank_lines": nonblank_count,
            })

    if not source_lines:
        raise ValueError("清单中没有可编排的非空源码行")
    return file_statistics, source_lines


def paginate(lines: list[dict]) -> list[list[dict]]:
    full_count, remainder = divmod(len(lines), LINES_PER_PAGE)
    if full_count < 2 * BOUNDARY_PAGES:
        return [lines[i:i + LINES_PER_PAGE] for i in range(0, len(lines), LINES_PER_PAGE)]

    # Assign one excess line per final page, in order, to avoid a short page in the tail.
    tail_start = (full_count - remainder) * LINES_PER_PAGE
    pages = [lines[i:i + LINES_PER_PAGE] for i in range(0, tail_start, LINES_PER_PAGE)]
    for offset in range(tail_start, len(lines), LINES_PER_PAGE + 1):
        pages.append(lines[offset:offset + LINES_PER_PAGE + 1])
    return pages


def prepare(manifest_path: Path, output_path: Path) -> dict:
    if manifest_path == output_path:
        raise ValueError("输出不能覆盖源码清单")
    files, lines = gather_sources(manifest_path, output_path)
    full_pages = list(enumerate(paginate(lines), 1))
    if len(full_pages) > 2 * BOUNDARY_PAGES:
        selected = full_pages[:BOUNDARY_PAGES] + full_pages[-BOUNDARY_PAGES:]
    else:
        selected = full_pages

    return {
        "file_count": len(files),
        "physical_lines": sum(file["physical_lines"] for file in files),
        "nonblank_lines": len(lines),
        "full_page_count": len(full_pages),
        "submitted_page_count": len(selected),
        "submitted_original_lines": sum(len(page) for _, page in selected),
        "files": files,
        "pages": [
            {"page": page_number, "source_page": source_page, "lines": page}
            for page_number, (source_page, page) in enumerate(selected, 1)
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="有序的源码文件清单（UTF-8 JSON）")
    parser.add_argument("output", type=Path, help="输出源码编排及页级来源的 JSON 路径")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        result = prepare(args.manifest.resolve(), output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, LookupError, TypeError) as error:
        parser.exit(1, f"源码编排失败：{error}\n")
    print(
        f"{result['file_count']} 个文件，{result['nonblank_lines']} 条非空原行，"
        f"全稿 {result['full_page_count']} 页，交存 {result['submitted_page_count']} 页"
    )


if __name__ == "__main__":
    main()
