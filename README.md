# 中药材种植溯源管理平台

种植户、质检员和采购商协作管理中药材从种源选育、田间管理、采收加工到流通溯源的全链条数据，确保每批药材可追溯至具体地块与农事操作。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 种源管理 | `seed_source` | 种源档案 | 品种名称、种源产地、供应单位 |
| 地块台账 | `plot` | 种植地块 | 地块编号、面积亩数、土壤类型 |
| 农事记录 | `cultivation` | 农事台账 | 操作类型、操作日期、使用农资 |
| 农药施用 | `pesticide` | 施药记录 | 农药名称、稀释倍数、施用面积 |
| 施肥管理 | `fertilizer` | 施肥记录 | 肥料名称、施用量、施用方式 |
| 灌溉排涝 | `irrigation` | 灌溉记录 | 灌溉方式、用水量、灌溉时段 |
| 生长观测 | `growth` | 观测记录 | 观测日期、株高厘米、叶片数 |
| 采收记录 | `harvest` | 采收批次 | 采收日期、采收部位、鲜重公斤 |
| 产地加工 | `processing` | 加工记录 | 加工方法、加工日期、成品名称 |
| 质量检测 | `quality_test` | 检测报告 | 检测项目、检测标准、检测结果 |
| 仓储管理 | `warehouse` | 入库记录 | 批次编号、入库数量、仓储条件 |
| 溯源码 | `trace_code` | 溯源码 | 溯源码号、关联批次、生成日期 |
| 认证管理 | `certification` | 认证档案 | 认证类型、认证机构、发证日期 |
| 采购订单 | `purchase` | 订单 | 采购商、药材品种、订购数量 |
| 出库发运 | `shipment` | 发运单 | 发运批次、承运单位、发运日期 |
| 退货处理 | `return_order` | 退货单 | 退货原因、退货数量、申请日期 |
| 行情监测 | `price_trend` | 行情数据 | 药材品种、市场报价、报价日期 |
| 产量年报 | `annual_output` | 年报统计 | 统计年度、总产量公斤、平均亩产 |

## 领苗看板与领苗交接单（种源管理新增）

地块台账的领苗安排由「领苗看板」承载，核心单据是新模块 `seed_handover`（领苗交接单），
领域逻辑集中在 `backend/app/services/seed_board.py`，专用路由在
`backend/app/routers/seed_board.py`，前端页面为 `frontend/src/views/SeedBoardView.vue`
（看板，路由 `/seed-board`）与 `HandoverView.vue`（原交接单，路由 `/handover/:no`）。

业务链路：

1. 种植户在看板按**种源登记编号**选择剩余苗源和待种地块，提交领取请求 →
   在一个 `BEGIN IMMEDIATE` 多模块事务内原子创建领苗交接单（状态 `待接手`）、
   占用唯一苗份（`苗份编号`）并扣减该编号库存。
2. 地块负责人在交接单页执行**接手**（`已接手`，记录接手人与时间）。接手页面断开后，
   按交接单号重新打开原单即可查明是否已经领到（`GET /api/seed-board/handovers/{单号}`）。
3. 供应员对种源提交**产地更正**：更正前后产地、依据编号/名称、版本全部写入
   `seed_source.产地更正记录`，当前产地更新、版本递增（V1.0 → V1.1），前后值都可核对。
4. 地块台账**签收/确认领取**（`已签收`）时，把「本次确认当时的有效产地依据」冻结进
   交接单的确认快照，并自动在 `cultivation` 写入「领苗确认」种植记录，关联
   `种源登记编号`、`关联领苗交接单`、`产地依据编号/名称/版本`。
5. 次日登记播种调用播种接口，只接受 `已签收` 且有效的交接单，生成 `SOW-xxxx` 播种
   记录，产地依据取签收冻结快照（不随后续更正改写）；未签收、已失效、地块不匹配一律拒绝。

关键不变量：

- **编号独立计量**：库存按种源登记编号（不是供应单位）记账；同一供应单位的两个编号在
  看板各占一行，领取甲号不消耗乙号的苗。
- **同一份苗只给一块地**：领取的检查-占用在 SQLite 写事务内完成，并发请求被
  `BEGIN IMMEDIATE` 串行化；多线程同时抢最后一份时仅一个请求成功，失败回执指明
  已占用的地块与交接单号。
- **状态机**：`待接手 → 已接手 → 已签收`；`待接手/已接手` 可 `失效` 并释放苗份，
  `已签收` 不可失效；失效交接单永远不能登记播种。重复接手/签收/播种均幂等。
- **更正与签收相遇**：更正先于签收时，签收冻结的就是更正后有效依据，核查接口同时返回
  领用当时快照、签收确认快照和更正历史，可按这次确认回查当时依据；更正晚于签收则不
  改写本次确认。落败地块没有苗份占用，也不能凭赢家交接单为自己登记播种。

主要接口（业务回执统一为 `{ ok, message, entry? }`）：

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/seed-board` | 看板聚合：逐编号剩余苗源、按地块的交接、更正记录、统计 |
| `POST /api/seed-board/claims` | 领取苗种：`{种源登记编号, 地块编号, 种植户, 领取份数}` |
| `GET /api/seed-board/handovers/{key}` | 原交接单详情 + 持有人核查 + 更正适用性 + 播种闸门 |
| `GET /api/seed-board/verify/{key}` | 同上的播种前核查视图 |
| `POST /api/seed-board/handovers/{key}/take-over` | 接手：`{接手人}`，重复调用幂等 |
| `POST /api/seed-board/handovers/{key}/sign` | 签收确认；写地块种植记录并冻结产地依据 |
| `POST /api/seed-board/handovers/{key}/void` | 失效：`{失效原因}`，释放苗份 |
| `POST /api/seed-board/sources/{编号}/origin-correction` | 供应员产地更正（前后值留痕、版本递增） |
| `GET /api/seed-board/sources/{编号}/origin-corrections` | 某编号更正前后值与版本链 |
| `POST /api/seed-board/sowing` | 凭已签收交接单登记播种 |

也可走通用资源路由：`/api/seed_handover` 的列表/详情/登记，以及
`POST /api/seed_handover/{id}/actions`（动作 `接手`/`签收`/`失效`，参数放 `values`
或请求体顶层字段）；产地更正也支持 `POST /api/seed_source/{id}/actions`
（动作 `产地更正`）。路径别名 `/api/seed_source/board`、`/api/seed_source/claims`、
`/api/seed-handovers/{key}/...`、`/api/sowing` 等同样可用。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
