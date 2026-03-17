# Starrail Radar

面向《崩坏：星穹铁道》社区舆情分析的 MVP 项目骨架。

当前版本包含：

1. SQLite 数据库初始化
2. 样例评论导入
3. 文本清洗
4. 规则版情绪识别、议题识别、风险识别
5. 日报 Markdown 生成
6. React 主看板入口
7. DeepSeek LLM 日报生成入口
8. 自然语言舆情分析助手
9. B站关键词真实评论采集
10. 批量采集任务配置
11. FastAPI 服务入口
12. 自然语言自动规划并执行完整工作流
13. 事件日期候选事实与确认事实入库
14. Streamlit 看板保留为旧版原型入口

## 快速开始

```powershell
cd starrail_radar
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m starrail_radar.scripts.run_demo_pipeline
python app.py --host 127.0.0.1 --port 8000
```

执行完后会生成：

1. `data/starrail_radar.db`
2. `outputs/reports/*.md`

然后直接打开：

`http://127.0.0.1:8000/`

## 主展示入口

当前默认展示入口已经切换为：

`FastAPI + React`

推荐启动方式：

```powershell
.\scripts\start_dashboard.ps1
```

这个脚本会：

1. 检查前端依赖
2. 自动构建 `frontend/`
3. 启动统一 Web 服务
4. 在 `http://127.0.0.1:8000/` 提供 React 主看板

如果你想单独开发 React 前端：

```powershell
cd frontend
npm install
npm run dev
```

开发态地址：

`http://127.0.0.1:5173/`

说明：

1. `starrail_radar/frontend/` 是当前主前端代码
2. `starrail_radar/dashboard.py` 仍保留为 Streamlit 原型页面，便于回看早期版本或做快速调试

## 配置 DeepSeek

1. 复制 `.env.example` 为 `.env`
2. 填入你自己的新 API key，不要把 key 写进代码
3. 先测试连通性，再生成 LLM 日报

```powershell
Copy-Item .env.example .env
python -m starrail_radar.scripts.check_deepseek
python -m starrail_radar.scripts.generate_llm_report
```

## 自然语言分析助手

可以直接输入一句需求，让工作流自动解析任务并生成分析结果：

```powershell
python -m starrail_radar.scripts.run_analysis_assistant "请分析当前数据库中关于火花宣传节点的舆情变化，输出热点议题和风险点"
```

也可以直接在 React 主看板底部的“分析工作台”中输入需求。

## 真实数据采集

当前已落地第一版 B站真实数据接口：

```powershell
python -m starrail_radar.scripts.collect_bilibili_keyword --keyword "火花 星穹铁道" --max-videos 3 --comments-per-video 10 --reset-db
```

如果你更习惯在工作区根目录操作，也可以直接运行：

```powershell
.\scripts\collect_bilibili.ps1 -Keyword "火花 星穹铁道" -MaxVideos 3 -CommentsPerVideo 10 -ResetDb
```

需要清空当前数据库时：

```powershell
.\scripts\reset_database.ps1
```

## 批量任务

示例批量任务文件在：

`configs/batch_collection.template.json`

运行方式：

```powershell
python -m starrail_radar.scripts.collect_batch --config configs/batch_collection.template.json
```

或者在工作区根目录执行：

```powershell
.\scripts\collect_batch.ps1 -ConfigPath ".\starrail_radar\configs\batch_collection.template.json"
```

## API 服务

启动 FastAPI：

```powershell
python -m starrail_radar.scripts.run_api --host 127.0.0.1 --port 8000
```

或者在工作区根目录执行：

```powershell
.\scripts\start_api.ps1
```

如果你希望直接打开完整前端界面，而不只是 API：

```powershell
.\scripts\start_dashboard.ps1
```

常用接口：

1. `GET /health`
2. `GET /overview`
3. `GET /events`
4. `POST /events`
5. `POST /collect/bilibili`
6. `POST /collect/batch`
7. `POST /analyze/request`
8. `POST /workflow/full`
9. `GET /knowledge/summary`
10. `GET /knowledge/match`
11. `GET /facts`
12. `GET /fact-candidates`
13. `POST /resolve/event-dates`

## 一句话完整工作流

系统已经支持：

1. 输入一段自然语言需求
2. 自动生成采集计划
3. 自动保存这份计划为中间配置文件
4. 自动执行采集、分析和报表生成

命令行运行：

```powershell
python -m starrail_radar.scripts.run_full_workflow --request "请分析火花从立绘公布到正式上线期间的舆情变化，重点看宣传效果、风险点和讨论重心变化"
```

或者在工作区根目录执行：

```powershell
.\scripts\run_full_workflow.ps1 -RequestText "请分析火花从立绘公布到正式上线期间的舆情变化，重点看宣传效果、风险点和讨论重心变化"
```

生成的中间配置文件会保存在：

`configs/generated/`

## 事件日期解析

当前已支持第一版事件日期自动解析：

1. 根据自然语言需求自动规划事件节点
2. 基于公开 B站搜索结果查找候选来源
3. 将候选事实写入 `fact_candidates`
4. 将高置信结果写入 `facts`
5. 自动同步回 `event_nodes`

命令行运行：

```powershell
python -m starrail_radar.scripts.resolve_event_dates --request "请补全火花从立绘公布到火花PV发布期间的事件日期"
```

或者在工作区根目录执行：

```powershell
.\scripts\resolve_event_dates.ps1 -RequestText "请补全火花从立绘公布到火花PV发布期间的事件日期"
```

说明：

1. `configs/knowledge/` 存放静态知识库，可长期复用
2. `facts` / `fact_sources` / `fact_candidates` 存放动态事实知识，可持续增量更新
3. 当前权威来源优先级先落在公开 B站官方视频，后续可继续接米游社、微博等来源

## 建议的下一步

1. 继续接入米游社或微博等第二数据源
2. 为角色案例增加事件节点表
3. 用人工标注样本替换规则版情绪分析
4. 在分析层增加事件时间线、方面级情感分析和异常检测
