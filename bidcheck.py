import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree


SUPPORTED_SUFFIXES = {".docx", ".txt"}
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def read_document(path):
    if path.suffix.lower() == ".txt":
        return path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".docx":
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        root = ElementTree.fromstring(xml)
        paragraphs = []
        for paragraph in root.iter(f"{WORD_NS}p"):
            text = "".join(node.text or "" for node in paragraph.iter(f"{WORD_NS}t"))
            if text:
                paragraphs.append(text)
        return "\n".join(paragraphs)
    raise ValueError(f"不支持读取 {path.suffix} 文件内容")


def load_manifest(path):
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取检查清单：{exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("检查清单根节点必须是 JSON 对象")
    for key in ("required_files", "required_terms", "consistency_checks"):
        if key in manifest and not isinstance(manifest[key], list):
            raise ValueError(f"检查清单字段 {key} 必须是数组")
    return manifest


def scan_directory(directory, manifest):
    root = Path(directory)
    if not root.is_dir():
        raise ValueError(f"目录不存在：{root}")

    files = sorted(path for path in root.rglob("*") if path.is_file())
    supported = [path for path in files if path.suffix.lower() in SUPPORTED_SUFFIXES]
    unsupported = [
        path.relative_to(root).as_posix()
        for path in files
        if path.suffix.lower() not in SUPPORTED_SUFFIXES
        and path.name != "manifest.json"
    ]
    documents = {}
    read_errors = []
    for path in supported:
        relative = path.relative_to(root).as_posix()
        try:
            documents[relative] = read_document(path)
        except (OSError, zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
            read_errors.append({"file": relative, "error": str(exc)})

    results = []
    for pattern in manifest.get("required_files", []):
        if not isinstance(pattern, str):
            raise ValueError("required_files 中的项目必须是字符串")
        matches = [
            path.relative_to(root).as_posix()
            for path in files
            if re.search(pattern, path.name, re.IGNORECASE)
        ]
        results.append({
            "type": "required_file",
            "check": pattern,
            "status": "pass" if matches else "fail",
            "matches": matches,
        })

    all_text = "\n".join(documents.values())
    for term in manifest.get("required_terms", []):
        if not isinstance(term, str):
            raise ValueError("required_terms 中的项目必须是字符串")
        results.append({
            "type": "required_term",
            "check": term,
            "status": "pass" if term in all_text else "fail",
        })

    for check in manifest.get("consistency_checks", []):
        if not isinstance(check, dict):
            raise ValueError("consistency_checks 中的项目必须是对象")
        label = check.get("label")
        expected = check.get("expected")
        if not isinstance(label, str) or not isinstance(expected, str) or not label or not expected:
            raise ValueError("一致性检查必须包含非空 label 和 expected")
        conflicts = []
        label_pattern = re.compile(
            rf"{re.escape(label)}\s*[:：]\s*([^\r\n]{{1,120}})", re.IGNORECASE
        )
        for filename, text in documents.items():
            for match in label_pattern.finditer(text):
                actual = match.group(1).strip(" \t,，;；。")
                if expected not in actual:
                    conflicts.append({"file": filename, "found": actual[:120]})
        results.append({
            "type": "consistency",
            "check": f"{label} = {expected}",
            "status": "fail" if conflicts else "pass",
            "conflicts": conflicts,
        })

    return {
        "directory": str(root),
        "scanned_files": list(documents),
        "unsupported_files": unsupported,
        "read_errors": read_errors,
        "results": results,
    }


def render_markdown(report):
    lines = ["# 投标文件预检报告", "", f"检查目录：`{report['directory']}`", ""]
    lines.append(f"已读取文件：{len(report['scanned_files'])}")
    if report["unsupported_files"]:
        lines += ["", "## 未检查内容", "",
                  "以下格式未读取正文，请人工检查；文件名可能已参与必备材料匹配："]
        lines += [f"- `{name}`" for name in report["unsupported_files"]]
    if report["read_errors"]:
        lines += ["", "## 读取失败", ""]
        lines += [f"- `{item['file']}`：{item['error']}" for item in report["read_errors"]]
    lines += ["", "## 检查结果", ""]
    if not report["results"]:
        lines.append("检查清单为空；未执行规则。")
    for item in report["results"]:
        icon = "通过" if item["status"] == "pass" else "需处理"
        lines.append(f"- **{icon}** `{item['check']}`")
        for filename in item.get("matches", []):
            lines.append(f"  - 匹配文件：`{filename}`")
        for conflict in item.get("conflicts", []):
            lines.append(
                f"  - `{conflict['file']}`中发现：`{conflict['found']}`"
            )
    lines += [
        "",
        "> 此工具仅按清单做文件名、文本和指定字段检查，不判断投标资格、技术响应或法律合规。请人工复核全部材料。",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="离线检查投标材料是否漏项及指定字段是否不一致"
    )
    parser.add_argument("directory", help="包含投标材料的目录")
    parser.add_argument(
        "--manifest", default="manifest.json", help="JSON 检查清单路径（默认 manifest.json）"
    )
    parser.add_argument("--output", help="将 Markdown 报告写入此路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON 报告")
    parser.add_argument(
        "--strict-unsupported",
        action="store_true",
        help="发现无法读取的文件格式时以状态码 2 退出",
    )
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(Path(args.manifest))
        report = scan_directory(args.directory, manifest)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    output = (
        json.dumps(report, ensure_ascii=False, indent=2)
        if args.json
        else render_markdown(report)
    )
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
        print(f"报告已写入：{args.output}")
    else:
        print(output, end="")

    failed = any(result["status"] == "fail" for result in report["results"])
    if report["read_errors"] or failed:
        return 1
    if args.strict_unsupported and report["unsupported_files"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
