# Agent Skills

可供支持 [Agent Skills 标准](https://agentskills.io/specification)的 Agent 安装和使用的技能集合。

## 软件著作权申请材料

[`software-copyright-application`](skills/software-copyright-application/SKILL.md) 根据用户提供的软件仓库、申报信息和参考模板，制作或核验中国大陆计算机软件著作权登记申请材料。

支持单个或多个软件项目，覆盖：

- 核对申报软件名称、版本、权属信息与代码基线。
- 编写申请表和用户操作手册。
- 根据人工确认的文件清单编排源程序鉴别材料，记录文件摘要与行号来源。
- 核验申请表指定字段的字数，并核对成品与签章清单。

仓库提供通用工作流与辅助脚本。实际使用时需要提供自己的项目仓库、参考模板和申报信息。

## 安装

使用 [skills CLI](https://github.com/vercel-labs/skills)，在具有所需 Node.js 环境的终端运行：

```shell
npx skills add F-Kapok/agent-skills --skill software-copyright-application
```

按提示选择 Agent，或明确指定：

```shell
# Codex
npx skills add F-Kapok/agent-skills --skill software-copyright-application -a codex

# Claude Code
npx skills add F-Kapok/agent-skills --skill software-copyright-application -a claude-code
```

默认安装到当前项目，追加 `-g` 可安装到用户级。其他受 CLI 支持的 Agent 可以在交互界面选择。

也可以将整个 `skills/software-copyright-application/` 文件夹复制到目标 Agent 的技能目录。技能目录与加载方式以该 Agent 的文档为准。

## 使用示例

在已安装技能的 Agent 中输入：

```text
请使用 software-copyright-application 技能，根据 ./my-project 的项目源码
和 ./templates 的参考材料，准备软件著作权登记申请材料。
软件名称为“示例管理系统”，版本为 V1.0，输出到 ./deliverables。
无法确认的申报信息请标记为“待确认”。
```

在 Codex 中可用 `$software-copyright-application` 显式调用，在 Claude Code 中可用 `/software-copyright-application` 调用。

## 运行环境与辅助脚本

两个内置脚本使用 Python 3.10 及以上版本，仅依赖 Python 标准库。以下命令在 `skills/software-copyright-application/` 目录运行：

```shell
# 校验 DOCX 申请表或从其他格式提取的 JSON 字段
python scripts/validate_form.py ./application.docx
python scripts/validate_form.py ./application-fields.json

# 根据人工核对过的清单生成源码编排数据
python scripts/prepare_source.py ./source-manifest.json ./source-layout.json
```

申请表 JSON 的字段为：

```json
{
  "软件的主要功能": "实际提交的主要功能全文",
  "软件的技术特点": "实际提交的技术特点全文"
}
```

内置校验口径为“主要功能至少 500 个汉字、技术特点最多 100 个字符”，这是本技能的工作约定。使用时应核对用户模板与当次受理要求；需要调整时同步修改技能说明和脚本常量。

源码清单格式、统计口径、分页行为及材料处理方法见 [材料处理与检查](skills/software-copyright-application/references/materials.md)。源码编排脚本输出 JSON，Word/PDF 的排版与导出由 Agent 在实际环境中完成。

编辑 DOCX 可按需使用 `python-docx`；导出 PDF 需要可用的 Word、LibreOffice 或其他导出工具；截图需要浏览器或其他界面访问能力。应由使用者的 Agent 环境提供这些能力。

## 仓库结构

```text
skills/
└── software-copyright-application/
    ├── SKILL.md
    ├── agents/openai.yaml
    ├── references/materials.md
    └── scripts/
        ├── prepare_source.py
        └── validate_form.py
```

通用工作流位于 `SKILL.md`。`agents/openai.yaml` 是可选的 OpenAI 界面元数据，其他 Agent 可按自身支持情况处理。

## 许可证

本仓库中的技能说明和脚本使用 [MIT License](LICENSE)。使用者提供的源码、模板和申报材料，其权利归各自权利人所有。
