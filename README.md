# 课拍智记 · 课堂拍照一体化笔记与日程管理系统

> 拍一张课堂照片，自动完成 **识别 → 笔记归档 → 待办提取 → 到点提醒** 一条链路。

这是"课拍智记"项目的可运行原型（MVP），用于课程实践演示、校内内测与创业赛路演。

---

## 1. 三十秒跑起来

**Windows 用户**：双击 `start.bat`，首次会自动建虚拟环境并装依赖，然后浏览器打开 http://127.0.0.1:8000

**命令行**：

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

想让手机也能访问（同一 Wi-Fi 下拍照演示）：

```bash
python run.py --host 0.0.0.0
# 启动后会打印 http://192.168.x.x:8000，手机浏览器直接打开
```

---

## 2. 当前实现到哪一步

| 模块 | 状态 | 说明 |
|---|---|---|
| 拍照 / 相册上传 | ✅ | 网页直接调摄像头，手机端 `capture="environment"` |
| OCR 识别 | 🟡 演示引擎 | 默认 `mock`，返回内置样例；**接真实识别只需改一个环境变量**（见第 5 节） |
| 四类信息分类 | ✅ | 知识点 / 作业 / 测验 / 考试，规则式，可解释、可增补 |
| 中文时间抽取 | ✅ | 「第12周周五」「本周五」「11月28日」「下周三」「3天后」「月底」等 |
| 按课程自动归档 | ✅ | 拍摄时间 → 课时 → 课程，三级降级匹配 |
| 待办生成 | ✅ | 抽取候选 → **人工确认后入库**（不自动写，避免错误传导） |
| 统一日程周视图 | ✅ | 课表 + 当天到期待办同屏 |
| 复习卡片 | ✅ | 知识点自动转问答卡，记忆盒算法排复习 |
| 本地存储 | ✅ | SQLite 单文件 + 本地图片目录，无任何上传接口 |
| 大模型接入 | ⬜ 待做 | 见第 5 节预留的适配位 |

---

## 3. 目录结构

```
.
├── app/
│   ├── main.py          # FastAPI 路由，全部接口
│   ├── config.py        # 配置（OCR 引擎、学期起始、节次时段）
│   ├── db.py            # SQLite 表结构与读写
│   ├── archive.py       # 拍摄时间 → 课程/课时的归档匹配
│   ├── seed.py          # 首次启动的演示数据
│   ├── nlp/
│   │   ├── timeparse.py # 中文时间表达式 → 具体日期
│   │   └── classifier.py# 四类分类 + 待办抽取 + 卡片生成
│   └── ocr/
│       ├── __init__.py  # 引擎切换
│       ├── base.py      # 接口定义
│       ├── mock.py      # 零依赖演示引擎
│       └── paddle.py    # PaddleOCR 真实识别（懒加载）
├── web/                 # 前端（原生 JS，无构建步骤）
├── data/                # 运行时生成：app.db + uploads/（已 gitignore）
├── run.py               # 启动入口
├── start.bat            # Windows 一键启动
└── requirements.txt
```

---

## 4. 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查，返回当前 OCR 引擎 |
| GET | `/api/overview` | 首页概览：今日课程、逾期、今天截止 |
| POST | `/api/notes/upload` | **核心链路**：图片 → 识别 → 分类 → 归档 → 候选待办 |
| GET | `/api/notes` | 笔记列表 |
| GET/POST | `/api/courses` | 课程与课表 |
| POST | `/api/courses/import` | CSV 导入课表（课程名,教师,星期,起节,止节,地点） |
| GET | `/api/schedule?week_offset=0` | 周视图 |
| GET/POST/PATCH/DELETE | `/api/todos` | 待办增删改查 |
| POST | `/api/todos/bulk` | 批量确认候选待办 |
| GET/POST | `/api/cards` | 复习卡片 |
| POST | `/api/cards/{id}/review` | 复习反馈，更新记忆盒 |
| GET | `/api/stats` | 使用统计（路演材料用） |

自动生成接口文档：http://127.0.0.1:8000/docs

---

## 5. 接入真实识别 / 大模型（预留位）

### 5.1 换 OCR 引擎

```bash
pip install paddlepaddle paddleocr
set OCR_ENGINE=paddle          # Windows
export OCR_ENGINE=paddle       # macOS / Linux
python run.py
```

`app/ocr/paddle.py` 已写好：懒加载 + 失败降级（装不上也不会让服务起不来，只会在前端提示）。

要换成微信 OCR、百度 OCR、或云端大模型，只需新增一个实现 `recognize(image_path) -> OcrResult` 的类，在 `app/ocr/__init__.py` 的 `get_engine()` 里加一个分支。**其余代码一行不用动。**

### 5.2 接入大模型做语义抽取

现在的待办抽取是**规则式**（关键词 + 时间词典），优点是离线、可解释、零成本。
如果要用大模型提升准确率（尤其是口语化板书、复杂公式），替换点很集中：

- `app/nlp/classifier.py` 的 `extract()` —— 改成调用模型返回 JSON 数组即可；
- 建议做成"规则优先、模型兜底"：规则命中就直接用（快、免费），
  规则没把握（`confidence < 0.6`）再调模型，成本可控。

配置位预留在 `app/config.py`，后续加 `LLM_BASE_URL` / `LLM_API_KEY` 即可。

---

## 6. 已知局限（也是后续迭代方向）

1. **手写潦草文字**：本地轻量 OCR 对手写连笔识别率下降，需要人工校对；
2. **复杂公式**：上下标、分式、希腊字母混排尚未覆盖，理工科板书仍是难点；
3. **多门课同日**：拍摄时间匹配不上时需手动指定课程（产品上保留了这一步，不做 100% 自动）；
4. **无多端同步**：当前纯本地，换设备需手动迁移 `data/` 目录。

---

## 7. 数据与隐私

- 所有数据存放在本机 `data/` 目录，**没有任何上传接口**；
- 课堂照片仅存本地，删除笔记时同步删除图片；
- `data/` 已加入 `.gitignore`，不会误传到仓库。

> 合规提示：课堂板书与课件的著作权归教师/学校，本工具仅用于个人学习记录、不传播。
> 正式落地时需与试点学校签署使用协议，并提供"课程内容屏蔽"开关。
