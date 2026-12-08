# 桥镜修相·折叠相机皮腔漏光补片诊断

桥镜修相的 6 人维修台接收折叠相机。暗箱内相似的进光会被统记为漏光，新旧台架的读数漂移使备料靠师傅经验，反复采满六个测项会压缩拆机时间。本服务从拆机确认记录筛出可跨台架复用的指标，再向修补和复测台分派材料与补测。

## 业务流程

1. 09:05 从暗箱导入 bellows_intake_day03.csv，确认器材号、皮腔基底与实际拆机标签。
2. 09:20 将 2 台暗箱作为独立验证组，仅用其余暗箱的互信息排名表筛选测项。
3. 09:30 QB-01 进入许可图样补片，核对折脊编号、补片长度和同架复测方式。
4. 09:35 QB-02 交接缝维护台，避免将连续缝隙按孤立针孔局部贴补。
5. 09:40 QB-03 让密封台查镜板垫片，皮腔暂时保留。
6. 09:45 QB-04 的基底无历史参照，交师傅人工检查；QB-05 补做缺失的暗箱测项。
7. 10:00 值班负责人审核分流单、封存训练分组和每台可节省的测项秒数。

在每台训练暗箱内计算候选测项和拆机根因间的互信息，按入选票数及平均排名选择在多台架稳定的测项，再以高斯朴素贝叶斯分类针孔、接缝、镜板垫片。整台暗箱留出比较只使用训练多数类的基线，候选记录按基底支持、读数范围、必测项和概率口径依次校验。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:19542/healthz
```

示例配置启用模拟数据，适用于 localhost。API 文档位于
`http://127.0.0.1:19542/docs`。Python 必须为 **3.11.2**。
五个服务使用同一套 Compose，FastAPI 和计算 worker 共用 Python 镜像，
NGINX 提供本机 HTTP 入口，PostgreSQL 保存数据版本、计算和签审，Redis 提供 worker 唤醒与登录限流。

| 角色 | 演示账号 | 操作 |
|---|---|---|
| analyst | analyst@demo.local | 上传 CSV，提交异步计算 |
| reviewer | reviewer@demo.local | 查看审计，复核签发或退回 |
| viewer | viewer@demo.local | 查看数据、结果及签发清单 |

密码均为 `Yangfan-demo-2026`。通过 `POST /api/auth/login` 取得 JWT，
其余业务请求设置 `Authorization: Bearer <token>`。
`docker compose exec -T backend python -m scripts.seed_demo` 可重复初始化演示账号和快照。
独立部署时更新 `JWT_SECRET`、`DB_PASSWORD`，并将 `SEED_DEMO` 设为 `false`。

## 接口

| 流程 | 请求 |
|---|---|
| 读取字段与业务说明 | `GET /api/profile` |
| 读取样本版本和记录 | `GET /api/datasets`、`GET /api/datasets/{dataset_id}/rows` |
| 导入版本 | `POST /api/datasets`，请求体 UTF-8 CSV，头 `Content-Type: text/csv` 与 `X-Dataset-Name` |
| 提交计算 | `POST /api/runs`，JSON 为 `{"dataset_id":"…","options":{}}` |
| 轮询实算和查阅交接清单 | `GET /api/runs/{run_id}`、`GET /api/plans/{run_id}` |
| 记录复核 | `POST /api/plans/{run_id}/review`，JSON 为 `{"decision":"approved","note":"已核对明细"}`，退回用 `returned` |
| 导出已签发的工作清单 | `GET /api/plans/{run_id}/export` |

数据导入按内容哈希去重。CSV 须包含下列字段和唯一的 `case_id`。
`cohort` 接受 `history`（参考或训练）和 `candidate`（待计算）。

| 字段 | 类型 |
|---|---|
| `bench` | category |
| `base` | category |
| `crease_no` | number |
| `dark_dots` | optional_number |
| `seam_halo` | optional_number |
| `board_halo` | optional_number |
| `pressure_pct` | optional_number |
| `ambient_lux` | optional_number |
| `bellows_depth_cm` | optional_number |
| `tear_mm` | number |
| `confirmed_cause` | optional_category |

## 模型参数

- `confidence_floor` 自动开工所需最小分类概率，范围 0.5–0.999，默认 0.82。

计算状态为 `queued`、`running`、`succeeded`、`failed`。
计算失败通过 run 的 `error` 返回，修正输入后可提交新 run。
种子由 `backend/src/business/demo.py` 生成，模型拟合与业务分流位于 `backend/src/business/`。
底层 API、存储和签审在 `backend/src/`，镜像启动与演示数据初始化位于 `backend/`。
本地开发可在 `backend/` 下安装 `requirements.txt`，设置 Compose 中的四个连接及认证变量并运行
`uvicorn src.main:app` 和 `python -m src.worker`。

停止栈用 `docker compose down`。项目采用 [MIT](LICENSE)。
