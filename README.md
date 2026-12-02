# 蒲环纺机·环形绕线架落纱相位复验

将台架编码器角度拟合为完整的周期密度，生成旋转一圈内的复验相位窗。

蒲环纺机售后试验室 · 7 人，负责检修后的环形绕线架空载复验。检修员在围护内完成空载测试，用编码器记录落纱触发相位。复验班按照参考组的典型触发角度复测和查找偏移批。

- 接近 359° 和 1° 的同一位置容易被表格分成两段。
- 只有圆均值时会掩盖同架的第二个常见触发位置。
- 一批偏离可能被另一批正常测次抵消，需要按复验批逐批检查。

**上游** 读取按绕线架与参考或复验批标识的编码器角度 CSV。

**下游** 将已签发的复验窗口和值班员要复测的异常批号交给台架班。

## 业务接口

| 模块 | 接口 |
|---|---|
| 落纱相位记录 | `GET /api/datasets` 查询，`POST /api/datasets` 按内容哈希登记 CSV |
| 相位窗验算 | `POST /api/runs` 提交异步计算，`GET /api/runs/{id}` 读取状态、结果和指标 |
| 绕线架复验检查 | `GET /api/domain/spool-recheck/{run_id}` 提供下游结构化数据，`GET /api/runs/{id}/csv` 导出明细 |
| 夜班补测调度 | `POST /api/runs/{id}/topup` 按过关机会排约，`GET /api/runs/{id}/topup` 读取计划与预约 |
| 补测读数 | `POST /api/bookings/{id}/start` 开测，`POST /api/bookings/{id}/readings` 提交追加读数 |
| 相位复验单 | `POST /api/runs/{id}/review` 复核签发，`GET /api/runs/{id}/handoff.csv` 导出已签发项目 |
| 审计 | `GET /api/audit` 读取导入、计算、签发、退回记录 |

## 模型与输入

**环形 von Mises 核密度与弧段概率质量**

每个参考相位贡献等权 von Mises 核，密度与 exp(64·cos(θ−θᵢ)) 成正比，使用 2πI₀(64) 归一化。以 1° 为间距枚举与输入宽度相同的弧段，借助周期 CDF 差计算概率质量。按局部极大的概率质量选至多 3 段，单段至少 12%，各段互不重叠，起止可跨 0°。用独立复验批的实际弧段命中率评估，总体至少 65%、每批至少 50%，与模型概率之差不超过 25 个百分点。窗口是台架复测位置建议。

| CSV 字段 | 含义 | 格式 |
|---|---|---|
| `sample_id` | 测次编号 | text |
| `frame` | 绕线架编号 | text |
| `batch` | 台架试验批号 | text |
| `split` | 样本用途 | 参考 / 复验 |
| `phase_deg` | 落纱编码器相位（°） | 0–360 |

运行参数 `window_width` 默认 42，范围 18–90。每个复验窗按固定弧长搜索，360° 与零位连续。

数据不足或输入口径不成立时，任务返回 `failed` 及诊断信息。演示使用固定种子；可用数据版本 SHA-256、运行参数与依赖版本复现。

## 夜班补测

台架时段紧张时，分析员为计算单创建一份补测计划（`slots` 时段数、`target_size` 各批预定测次）。按各复验批已测次数与命中数，以模型窗口概率为先验做 Beta 后验预测，精确估计补足预定测次后整架通过原验收门槛的机会，按机会从高到低整架排约，无望或已达标的架不占时段。同一计算单只有一份计划，重复提交不重复占位；并发预约由数据库唯一约束保证不占同一时段。

追加读数分批提交，收齐该批预定次数才并入原批；并入后自动重排未开测的预约，已开测的安排照旧。复验检查接口逐架给出预约状态、补足后过关机会和补测后判定。

## 启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:19531/healthz
```

API `http://127.0.0.1:19531`，OpenAPI 入口 `/docs`，数据库端口 `18031`（loopback）。
网关、FastAPI、计算 worker、MySQL 8、Redis 均由 Compose 管理。SQLAlchemy 负责持久化，scikit-learn/NumPy 与 SciPy 用于计算。

默认演示账号的邮箱为 `analyst@demo.local`、`reviewer@demo.local` 和 `viewer@demo.local`，统一密码 `Yangfan-demo-2026`。

| 角色 | 权限 |
|---|---|
| 分析员 `analyst` | 导入 CSV、提交计算、读取结果与导出 |
| 复核员 `reviewer` | 检查业务结果、签发或退回复核 |
| 观察员 `viewer` | 读取数据、计算、交接与审计 |

```bash
curl -fsS http://127.0.0.1:19531/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"analyst@demo.local","password":"Yangfan-demo-2026"}'
```

携带返回的 `token`，以 `Authorization: Bearer <token>` 访问业务接口。

## 演示班次

种子数据 `蒲环_落纱触发相位复验_2026-11-29.csv` 的文件可从数据版本接口导出。

1. 08:15 检修员导出蒲环_落纱触发相位复验_2026-11-29.csv。
2. 08:30 核查 3 台绕线架，每台两参考批 80 次和两复验批 50 次。
3. 08:45 输入 42° 的固定复验窗宽。
4. 08:50 核对 PH-R03 首选窗从 336° 至 18°，同时覆盖零位两侧。
5. 09:05 将 PH-R07-V1 零命中偏移批交故障组复验。
6. 09:20 复核员签发 PH-R03 和 PH-R11 复验窗。

## 维护

- 在容器内重播 seed，执行 `docker compose exec -T backend python -m scripts.seed_demo`。同内容只登记一次。
- 本地开发可安装 `backend/requirements.txt`，进入 `backend/` 后为 API 与 worker 设置相同的数据库和 Redis 连接，再分别运行 `uvicorn src.main:app` 和 `python -m src.worker`。
- `backend/src/business` 存放数据生成、核心算法和业务交接，`models/routes/services` 管理存储、认证、任务和复核，`scripts/seed_demo.py` 与 `migrations` 负责初始化。
- `BACKEND_PORT`、`DB_PORT` 控制本机端口，`SEED_DEMO` 控制启动演示数据，`DB_PASSWORD` 和 `JWT_SECRET` 配置连接与签名。部署时使用独立签名密钥及数据库密码，并关闭演示数据。
- `Role`、`Stage`、`Decision` 位于 `src/constants/workflow.py`，用于 JWT、运行响应和复核接口。
- 停止本项目用 `docker compose down`，保留数据库与计算产物命名卷。

本项目采用 MIT 许可，详见 LICENSE。
