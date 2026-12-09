# A1、K0、MI08 与四国政策报告｜同事精简交接版

## 从哪里开始
1. `01_三套专家Skill与共享入口`：三套核心专业 Skill、参考合同、原生脚本与校验。
2. `03_四国最新报告`：美国12月5日、英国12月8日、德国和法国12月9日现存最新报告。浏览器直接打开。
3. `04_研究数据`：支持复核与修改的中间数据、原始来源索引与逐法档案。历史运行压缩包已仅保留研究资料，非可重放工程。
4. `02_可选辅助工具`：AU与VIS；Library原接口位于01目录，按需使用。

## 三个编辑入口
- K0：`01_三套专家Skill与共享入口/00_总体架构/共享参考/K0/SKILL.md`。
- A1：`01_三套专家Skill与共享入口/03_A1_共享行业结构平台/1_Skill/build-product-structure-library/SKILL.md`。
- MI08：`01_三套专家Skill与共享入口/17_MI08_法规政策/1_Skill/mi08-expert/skills/mi08-policy-expert/SKILL.md`，同级三个阶段分别为政策版图、政策世界模型、产品影响与需求。最新专题合同已放在 MI08 入口的 `references/mi08/专题综合合同.md`。

## 最简运行方式
在01目录中执行以下命令（Python 3.10+，外部资料获取与AI研究由主持环境执行）：

```bash
python -m pip install -r requirements_group.txt
python group_entry.py prepare --workspace ./workspaces/fr --industry-id e-cigarette --region FR --purpose '雾化产品政策研究' --as-of 2026-12-09
# 新市场根据 bootstrap_request.json 与 bootstrap_prompt.md 实际取证并生成候选，再 commit：
python group_entry.py commit --workspace ./workspaces/fr --candidate ./workspaces/fr/bootstrap_candidate.json
python group_entry.py context --workspace ./workspaces/fr --expert A1
# 按 A1 原生 Skill 完成研究；按命令帮助登记实际状态、引用。
python group_entry.py context --workspace ./workspaces/fr --expert MI08
# 按 MI08 原生入口及三个阶段 Skill 执行。
```

研究顺序：K0 行业认知 → A1 产品结构 → MI08 政策研究 → 质量检查及报告。已有 MI04/MI06/MI01 数据可按范围引用，没有则记录缺口或从有权来源补证。其他角色仍保留为历史接口，不必安装。AU、VIS、Library 按需使用；不降低专业原生校验要求。

MI08 默认研究雾化电子烟。保留逐法档案、七表Excel、来源及证据定位、政策方向与实际执行、短期/中长期条件研判；正文按12个监管专题独立分析，不能以法规列表代替专题综合。

## 交接边界
本版移除双层小脑v2.1、递归必要性裁决Skill、父子研究方向覆盖门禁及相关共享接入、执行代码和强制使用要求。旧报告、数据字段及原生引擎兼容历史数据的接口不改写；历史名称不代表必须安装这些模块。仅精简交接副本，不改原工程。报告日期及事实未重研。美国/英国旧报告范围和法德专项研究范围不同，均是历史候选研究，不是独立审批的法律意见。原注册表仍含未随包提供的完整专家群及企业数据库路径，不可视为已接入。原生美国规则计算不得直接套用于其他辖区。无授权的完整FMCG和Library库未附。分享研究数据前确认同事的内部访问权限。
