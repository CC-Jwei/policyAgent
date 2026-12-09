# policyAgent

雾化产品政策研究的专家群。改研究规则改 `skills/`，改主持流程改根目录的 `group_entry.py`。术语见 `CONTEXT.md`，接手说明见 `docs/handoff/`。

## 目录

| 路径 | 内容 |
|---|---|
| `skills/` | Skill 包。K0、A1、MI08 是当前三条主线，其余是历史接口 |
| `core/shared/` | 行业底稿、跨专家协议、发布标准和依赖登记 |
| `docs/handoff/` | 给人看的接手说明 |
| `out/` | 四国最新报告（`us` `uk` `de` `fr`） |
| `data/` | 复核用的研究数据 |
| `group_entry.py` | 编排入口 |

## 运行

在仓库根目录执行（Python 3.10+）：

```bash
python -m pip install -r requirements_group.txt
python group_entry.py prepare --workspace ./workspaces/fr --industry-id e-cigarette --region FR --purpose "雾化产品政策研究" --as-of 2026-12-09
python group_entry.py context --workspace ./workspaces/fr --expert A1
python group_entry.py context --workspace ./workspaces/fr --expert MI08
```

研究顺序：K0 行业认知 → A1 产品结构 → MI08 政策研究。外部取证和成稿由主持环境完成。

三个编辑入口：

- K0：`skills/k0/SKILL.md`
- A1：`skills/a1/build-product-structure-library/SKILL.md`
- MI08：`skills/mi08/mi08-expert/skills/mi08-policy-expert/SKILL.md`

交接边界、报告日期和未随包提供的历史路径，见 `docs/handoff/同事接手指南.md`。
