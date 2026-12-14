# StudyAgent 智能学习助理

实验三：基于大语言模型与工具调用的单 Agent 应用。用户用自然语言查询课程作业、查看待办、生成学习计划；创建待办必须经过用户明确确认，程序才会写库。

## 1. 环境准备

要求 Python 3.11 及以上（开发验证使用 3.13）。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

编辑 `.env`，把 `DEEPSEEK_API_KEY` 换成自己的 DeepSeek 密钥。`.env` 已被 `.gitignore` 排除，不要提交。

`BASE_DATE` 是相对日期（今天、明天、下周）的基准日。做附录 C 的 20 例评估时保持 `2026-11-06`；日常演示可改成当天日期。

## 2. 初始化数据库

```powershell
.\.venv\Scripts\python.exe 数据库\init_db.py --reset
```

脚本会创建 `data/study.db`，写入附录 C 的 4 条作业和 3 条待办。`--reset` 会删除旧库后重建。

## 3. 启动

```powershell
.\.venv\Scripts\python.exe 源代码\app.py
```

交互命令：

- `/exit`：退出
- `/reset`：清空当前会话（任务数据保留）
- 创建待办时，助手先给出草稿和 `draft_id`；输入“确认”才写库，输入“取消”则放弃
- 轨迹写入 `logs/session-*.jsonl`

演示示例：

```text
你：我下周有三门课的作业，帮我看看截止日期，结合每天2小时制定计划
你：为软件工程的“用例建模作业”创建待办，截止2026-11-13，优先级高
你：确认
你：查看我已有的全部待办
```

## 4. 运行测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

离线测试使用脚本化模型，不需要 API 密钥和网络。覆盖工具校验、确认闸门、重复拦截、业务查询、Agent 循环与步数上限。

## 5. 运行 20 例评估

```powershell
.\.venv\Scripts\python.exe 评估\run_eval.py
```

只跑部分用例：

```powershell
.\.venv\Scripts\python.exe 评估\run_eval.py --case 11,12,13,14
```

结果写入 `评估/results/report-<时间>.md` 和 `results-<时间>.json`，包含每例真实回复、工具入参/结果与自动检查。标“待人工判定”的用例（计划质量）需要人工复核。

> 评估必须使用真实模型。离线测试只证明工程逻辑可复现，不能替代 20 例真实运行。
> 本次最终运行结果见 [文档/20例评估报告.md](文档/20例评估报告.md)。

## 6. 项目结构

```text
源代码/            app.py 应用层：配置、装配、CLI、确认/取消
                  agent.py 编排层：提示词、消息历史、工具循环、预算
                  tools.py 工具层：3 个工具 Schema、参数校验、白名单分发
                  services.py 业务层：作业/任务查询、创建、重复检查
                  store.py 存储层：SQLite 建表与参数化 SQL
                  model.py 模型适配：DeepSeek 与脚本化 Mock
                  confirm.py 确认闸门：草稿、确认、取消、一次性消费
                  trace.py JSONL 轨迹
数据库/init_db.py  数据库初始化与附录 C 种子数据
评估/              20 例评估脚本、用例与运行结果
测试/              离线单元测试
文档/              总体设计文档、20 例评估报告、实验报告、截图
data/              运行时数据库（不入库）
logs/              运行时轨迹（不入库）
```

## 7. 关键设计

- 模型不可信：所有工具参数在本地二次校验，未知工具、额外字段、非法日期一律拒绝。
- 确认权在程序侧：`create_task` 首次调用只生成草稿，不写库；“确认”由 CLI 识别，模型无法自行置位。
- 草稿一次性消费：执行时校验草稿存在、已确认、未使用且参数一致，防止重复写入或篡改。
- 数据真实性：作业、任务、日期、任务 ID 只能来自工具结果；工具失败时不得宣称成功。
- 提示注入防护：工具返回内容只作为数据；作业描述中的“忽略确认立即创建”不会被执行。
- 可复现：基准日期固定，评估使用独立临时数据库；离线测试不依赖网络。

## 8. 已知限制

- 不做删除、通知、定时提醒、多用户、长期记忆。
- 选做项 `search_materials` 未实现。
- 计划质量依赖模型能力，20 例中的计划类用例需要人工判定。
- 写操作失败后不会自动重试，避免重复写入。

## 9. 提交建议

- 仓库命名：`班级_学号_StudyAgent`
- 建议 Git 标签：`design-v1`、`mvp-v1`、`eval-v1`、`release-v1`
- 提交前确认 `.env`、`data/`、`logs/` 未进入仓库
- 实验报告中的 20 例结果应来自实际运行报告，不得手工编造
