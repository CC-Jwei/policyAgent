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

德国、英国、美国、法国的已核对报告是另一条命令，不跑 K0 或 A1。一次执行把长报告和阅读版写进对应的 `out/<地区>/`：

```bash
python generate_report.py --region 德国
python generate_report.py --all
```

`python generate_de_report.py` 仍只写德国。`--all` 按美国、英国、德国、法国的顺序各写一份。地址写在 `report_countries.py`，模型不能追加。它从 `.env` 读取 DeepSeek 配置。摘录对不上原文，或阅读版过不了版式检查时，不留下该国这两份网页。下载原文和已核对摘录在 `data/<地区>-generated/`。判断只写摘录里有的话；没下载到的专题写成「无法判断」。

三个编辑入口：

- K0：`skills/k0/SKILL.md`
- A1：`skills/a1/build-product-structure-library/SKILL.md`
- MI08：`skills/mi08/mi08-expert/skills/mi08-policy-expert/SKILL.md`。给产品决策者的成稿另出阅读版，交付前跑同目录 `scripts/check_decision_report.py`

交接边界、报告日期和未随包提供的历史路径，见 `docs/handoff/同事接手指南.md`。
