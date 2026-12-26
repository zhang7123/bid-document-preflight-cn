# 标书预检 · Bid Document Preflight (China)

免费、离线的中文投标材料预检 CLI。按你提供的规则检查材料文件名是否缺项、DOCX/TXT 正文是否包含指定词，以及指定字段在文档中是否出现不一致。材料只在本机读取，不上传任何服务器，不需要 AI API 密钥。

**不是自动生成标书，也不判断投标资格、响应质量或法律合规。不能保证中标。** PDF、图片和扫描件目前不读取正文；若目录中有此类文件，报告会明确列出未检查内容。最终材料必须由人工逐项复核。

## 运行

需要 Python 3.9+，无第三方依赖。

```bash
python3 bidcheck.py /path/to/bid-folder --manifest manifest.example.json
```

使用自己的清单：

```bash
cp manifest.example.json my-bid-rules.json
python3 bidcheck.py ./bid-materials --manifest my-bid-rules.json --output preflight.md
```

`--json` 输出机器可读结果；`--strict-unsupported` 在存在 PDF 等未支持文件时返回状态码 2。发现漏项或指定字段冲突时返回状态码 1。

## 检查清单格式

```json
{
  "required_files": ["投标函", "报价", "营业执照"],
  "required_terms": ["项目名称：示例项目"],
  "consistency_checks": [
    {"label": "项目名称", "expected": "示例项目"}
  ]
}
```

必备文件规则是在文件**名称**中查找正则表达式；必备词语在可读取文档正文中查找。一致性规则查找 `标签：内容` 行，并确认内容包含预期值。清单需按具体招标文件要求自行维护。

## 测试

```bash
python3 -m unittest -v
```

## 为什么这个范围

不再做通用 AI 文案或平台已有的店铺分析功能。本工具只做标书提交前可重复、可本地验证的漏项/字段预检，重点是保密和透明展示未检查的格式。是否有人愿意付费仍未知；若考虑商业化，先向真实投标团队验证工作流程，再做行业清单模板或本地部署服务。仓库不会自动带来客户、收入或提现。

## 关键词

标书检查、投标文件检查、投标材料漏项、DOCX 一致性检查、bid document checker、China tender preflight、offline document audit、Python CLI
