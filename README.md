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
python run.py --region FR
python run.py --all
python run.py --region UK --step report
python run.py --region DE,FR --step k0,a1
```

`run.py` 把 K0、A1、MI08、阅读版验收合成一条命令。`--region` 指定地区，可重复或逗号分隔，也接受「法国」这类中文名；`--all` 一次跑美、英、德、法。`--step` 选择 `k0`、`a1`、`mi08`、`report` 的任意组合，省略则整链按这个顺序执行。一个工作区只绑定一个地区。

K0 没有同范围底稿时停下来等候选，不编造行业事实。`a1` 和 `mi08` 准备专家上下文；取证和成稿仍按对应 Skill 由主持环境完成。`report` 验收 `out/<地区>/` 里的产品决策阅读版。

三个编辑入口：

- K0：`skills/k0/SKILL.md`
- A1：`skills/a1/build-product-structure-library/SKILL.md`
- MI08：`skills/mi08/mi08-expert/skills/mi08-policy-expert/SKILL.md`。给产品决策者的成稿另出阅读版，交付前跑同目录 `scripts/check_decision_report.py`

交接边界、报告日期和未随包提供的历史路径，见 `docs/handoff/同事接手指南.md`。
