# Agent Skills

可供支持 [Agent Skills 标准](https://agentskills.io/specification)的 Agent 安装和使用的技能集合。

## 包含技能

| 技能标识 | 说明 |
| --- | --- |
| [`deploying-with-1panel`](skills/deploying-with-1panel/SKILL.md) | 自动分析任意单仓或多仓复杂项目，基于 **1Panel v2** 完成云服务器初始化、容器编排、OpenResty 反向代理、Let's Encrypt 证书签发、零停机一键部署与回退，并交付运维手册与凭据资料。 |
| [`software-copyright-application`](skills/software-copyright-application/SKILL.md) | 根据用户提供的软件仓库、申报信息和参考模板，制作或核验中国大陆计算机软件著作权登记申请材料。 |

---

## 1. 1Panel 生产环境自动化部署（`deploying-with-1panel`）

[`deploying-with-1panel`](skills/deploying-with-1panel/SKILL.md) 面向需要将 Web、移动端后端或多仓库全栈项目部署到 Linux 云服务器并由 **1Panel v2** 统一纳管的场景，覆盖：

- **自动分析项目与前置加固**：扫描代码仓库拓扑、分支、运行时版本（JDK / Node / pnpm / Flutter / Python / Go 等）、端口、上下文路径、WebSocket、数据库迁移与环境变量，提前规避容器缺字体（Kaptcha / POI 500）、非 root 日志卷权限、锁文件漂移与国内构建源限速问题。
- **自动生成密钥与详注环境文件**：按服务最小权限拆分 `/etc/<project>/*.env`（`0600`），自动生成并填入全部高强度随机密钥（JWT / AES / 内部通信密钥）及数据库、Redis、RustFS 凭据，逐项标注 `【已自动配置】` 与 `【必填/选填-待你填写】`。
- **一次性输出用户配合清单**：自动规划三级子域名（保留 `@` 与 `www`；使用 RustFS / MinIO 时同步规划控制台域名与 S3 API 域名），连同服务器只读 Git 部署公钥、安全组最小端口要求与非阻塞第三方凭据说明一次性汇总提供给用户。
- **1Panel 原生建站、HTTPS 与零停机一键发布**：通过本机 `/etc/1panel/agent.sock` 与 SSL 安全的 `proxy/*.conf` 完成站点创建、Let's Encrypt 自动续签绑定、面板原始端口收敛，并配置支持并发锁、`prev-*` 镜像回退点与静态快照的 1Panel「一键部署」计划任务。
- **全链路实证验收与双资料交付**：逐项探测容器健康、HTTPS `301/200`、验证码绘图、WebSocket 穿透、内部端点 `404` 封堵与私有桶 `403` 防泄漏，清理本地临时连接凭据后，在项目内归档《生产部署与一键发布手册》并输出《项目线上资料与凭据交付卡》。

配套参考手册位于 [`skills/deploying-with-1panel/references/`](skills/deploying-with-1panel/references/)。

---

## 2. 软件著作权申请材料（`software-copyright-application`）

[`software-copyright-application`](skills/software-copyright-application/SKILL.md) 根据用户提供的软件仓库、申报信息和参考模板，制作或核验中国大陆计算机软件著作权登记申请材料。

支持单个或多个软件项目，覆盖：

- 核对申报软件名称、版本、权属信息与代码基线。
- 编写申请表和用户操作手册。
- 根据人工确认的文件清单编排源程序鉴别材料，记录文件摘要与行号来源。
- 核验申请表指定字段的字数，并核对成品与签章清单。

仓库提供通用工作流与辅助脚本。实际使用时需要提供自己的项目仓库、参考模板和申报信息。

---

## 安装

使用 [skills CLI](https://github.com/vercel-labs/skills)，在具有所需 Node.js 环境的终端运行：

```shell
# 安装单个指定技能
npx skills add F-Kapok/agent-skills --skill deploying-with-1panel
npx skills add F-Kapok/agent-skills --skill software-copyright-application
```

按提示选择 Agent，或明确指定（追加 `-g` 可安装到用户级全局目录）：

```shell
# Codex
npx skills add F-Kapok/agent-skills --skill deploying-with-1panel -a codex -g

# Claude Code
npx skills add F-Kapok/agent-skills --skill deploying-with-1panel -a claude-code -g
```

也可以将 `skills/<skill-name>/` 文件夹直接复制到目标 Agent 的技能目录（如 `~/.agents/skills/`、`~/.claude/skills/` 或 `~/.codex/skills/`）。技能目录与加载方式以该 Agent 的文档为准。

## 使用示例

### `deploying-with-1panel`

```text
请使用 deploying-with-1panel 技能帮我将当前项目部署到线上云服务器：
- 服务器：203.0.113.88:22，账号 root，密码 xxxxxxxx
- 已备案域名：example.cn（预留 www 作为官网）
- 要求全部使用 1Panel 面板容器化部署、开启 HTTPS 并保证面板一键部署脚本可用。
```

### `software-copyright-application`

```text
请使用 software-copyright-application 技能，根据 ./my-project 的项目源码
和 ./templates 的参考材料，准备软件著作权登记申请材料。
软件名称为“示例管理系统”，版本为 V1.0，输出到 ./deliverables。
无法确认的申报信息请标记为“待确认”。
```

在 Codex 中可用 `$<skill-name>` 显式调用，在 Claude Code 中可用 `/<skill-name>` 调用。

## `software-copyright-application` 辅助脚本说明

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

内置校验口径为“主要功能至少 500 个汉字、技术特点最多 100 个字符”，这是本技能的工作约定。使用时应核对用户模板与当次受理要求；需要调整时同步修改技能说明和脚本常量。源码清单格式、统计口径、分页行为及材料处理方法见 [材料处理与检查](skills/software-copyright-application/references/materials.md)。编辑 DOCX 可按需使用 `python-docx`；导出 PDF 需要可用的 Word、LibreOffice 或其他导出工具；截图需要浏览器或其他界面访问能力。

## 仓库结构

```text
skills/
├── deploying-with-1panel/
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   └── references/
│       ├── 1panel-v2-api-and-nginx.md
│       ├── china-cloud-acceleration-and-pitfalls.md
│       └── deploy-script-and-handover-templates.md
└── software-copyright-application/
    ├── SKILL.md
    ├── agents/openai.yaml
    ├── references/materials.md
    └── scripts/
        ├── prepare_source.py
        └── validate_form.py
```

通用工作流位于各技能的 `SKILL.md`。`agents/openai.yaml` 是可选的 OpenAI 界面元数据，其他 Agent 可按自身支持情况处理。

## 许可证

本仓库中的技能说明和脚本使用 [MIT License](LICENSE)。使用者提供的源码、模板和申报材料，其权利归各自权利人所有。
