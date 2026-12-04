# 考古发掘资料管理系统

考古学家、发掘技师和文物修复师共同管理考古发掘探方，记录出土遗物遗存，鉴定修复后按发掘规程编制报告归档。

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
| 遗址登记 | `site_register` | 遗址档案 | 遗址编号、遗址名称、所属年代 |
| 探方布设 | `trench_layout` | 探方档案 | 探方编号、所属遗址、边长尺寸 |
| 地层记录 | `stratum_record` | 地层档案 | 所属探方、层位编号、土层描述 |
| 遗物登记 | `artifact_register` | 遗物档案 | 遗物编号、出土地点、出土层位 |
| 遗迹记录 | `feature_record` | 遗迹档案 | 遗迹编号、所属探方、遗迹类型 |
| 摄影记录 | `photography_log` | 照片档案 | 拍摄对象、拍摄类型、拍摄角度 |
| 绘图档案 | `drawing_archive` | 绘图记录 | 绘图编号、绘图对象、绘图类型 |
| 土样采集 | `soil_sample_tag` | 土样档案 | 样品编号、取样探方、取样层位 |
| 测年鉴定 | `dating_test` | 测年记录 | 送检样品、测年方法、测年结果 |
| 文物修复 | `restoration_record` | 修复档案 | 修复对象、病害类型、修复方法 |
| 保存环境 | `conservation_env` | 环境记录 | 保存空间、温度读数、湿度读数 |
| 陶器类型学 | `ceramic_typology` | 类型记录 | 器物编号、器型类型、纹饰描述 |
| 发掘日志 | `daily_journal` | 日志档案 | 发掘日期、所属探方、工作内容 |
| 测绘记录 | `survey_mapping` | 测绘数据 | 测绘对象、测绘方法、控制点数量 |
| 剖面高程确认单 | `elevation_confirmation` | 高程确认单 | 所属探方、剖面编号、当前基准、基准版本、测点记录、复核分段 |
| 田野报告 | `field_report` | 报告档案 | 报告编号、所属遗址、报告章节 |
| 学术论文 | `academic_paper` | 论文档案 | 论文标题、研究遗址、作者团队 |
| 合作团队 | `cooperation_team` | 团队档案 | 团队名称、所属机构、参与人员 |
| 公众传播 | `public_outreach` | 传播资料 | 资料名称、传播主题、目标受众 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 剖面高程确认单（高程核验一致性）

`elevation_confirmation` 把测绘高程与基准纳入同一份可复算记录，解决测绘高程与基准分开查看、
零点更正后结果不一致的问题。核心规则：

- **同一份测点记录复算**：确认单持有整组复核起点与全部控制点，高程 = 测点原始读数 + 基准版本零点更正量；
  层厚 = 同一基准版本下上下界测点高程差，共同零点平移不改变层厚。
- **原始读数冻结、基准只追加**：点位签认后原始读数不可改；补报新高程只追加新基准版本并更正共同零点，
  历史读数与已复核段的签名、采用基准全部保留，补正不会把已核段静默标成新结果。
- **跨探方隔离**：一个探方的同名控制点不允许接到另一探方的剖面对应确认单（签认时拒收）。
- **地层复核闸门**：地层记录「提交复核」必须关联本探方本地层的确认单，且测点能从同一记录复算，否则拒绝。
- **重开与验收**：换基准后可重新打开原单，查看未结段可沿用的已确认测点版本与测绘人员待复测原点；
  验收回执逐段给出「能否按整组旧测点继续复核／能否交现场使用／哪一方重新签测」。

领域接口（通用列表/登记/导出/动作仍走 `/api/elevation_confirmation`）：

| 接口 | 说明 |
| --- | --- |
| `POST /api/elevation-sheets` | 编制确认单（可同时登记整组起点） |
| `POST /api/elevation-sheets/{id}/points` | 点位签认（跨探方同名控制点拒收） |
| `POST /api/elevation-sheets/{id}/segments` | 登记复核分段及上下界测点 |
| `POST /api/elevation-sheets/{id}/segments/verify` | 分段层厚复核（已复核段不可静默重签） |
| `POST /api/elevation-sheets/{id}/corrections` | 补报新高程，追加基准版本并更正共同零点 |
| `POST /api/elevation-sheets/{id}/reopen` | 换基准后重开原单 |
| `GET /api/elevation-sheets/{id}/recompute` | 从同一份测点记录复算各版本高程与层厚 |
| `GET /api/elevation-sheets/{id}/acceptance` | 验收回执 |
| `POST /api/elevation-sheets/{id}/accept` | 验收结案 |
| `GET /api/elevation-sheets/tasks/resurvey` | 测绘人员待复测原点清单 |

场景端到端核验脚本：`backend/scripts/verify_elevation_scenario.py`
（后端启动后 `python -I scripts/verify_elevation_scenario.py`，覆盖 SURV-116 / STRA-1116
两段复核、零点更正 1 米、重开原单与验收回执全流程）。

