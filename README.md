# 高质量诗词数据采集系统

## 项目结构

```text
crawl_poetry/
├── crawler/
│   ├── site_baike.py
│   └── site_gushiwen.py
├── parser/
│   ├── baike_parser.py
│   ├── gushiwen_parser.py
│   └── html_utils.py
├── pipeline/
│   ├── cleaner.py
│   ├── merger.py
│   ├── quality.py
│   └── script_converter.py
├── scheduler/
│   ├── batch_scheduler.py
│   └── state.py
├── storage/
│   ├── base.py
│   ├── json_storage.py
│   └── sqlite_storage.py
├── examples/
│   ├── authors.txt
│   └── seed_urls.txt
├── config.py
├── errors.py
├── http_client.py
├── main.py
├── models.py
├── requirements.txt
└── utils.py
```

## 设计说明

- 主数据源：古诗文网，负责标题、作者、朝代、原文、译文、注释、赏析。
- 补充数据源：百度百科，主要补齐古诗文网缺失或质量较低的注释/赏析。
- 多源融合：默认以古诗文网为主，若注释或赏析过短，则自动拉取百度百科并合并。
- 断点续爬：`scheduler/state.py` 使用 SQLite 保存任务状态，程序中断后可继续执行。
- 反爬措施：随机 UA、随机 sleep、超时、重试、logging。
- 存储模式：支持 `json`、`sqlite`、`both`。
- 多作者批量：支持重复 `--author` 或 `--author-file` 批量种子。
- 作者分组导出：支持生成单次汇总 JSON，并按作者拆分 JSON 文件。

## 安装依赖

```bash
pip install -r requirements.txt
```

## 示例运行

直接抓取指定 URL：

```bash
python main.py \
  --urls-file examples/seed_urls.txt \
  --max-items 2 \
  --storage both \
  --export-json data/output/runs/manual_batch.json \
  --export-jsonl data/output/train.jsonl
```

按古诗文网列表页批量抓取：

```bash
python main.py \
  --dynasty 唐代 \
  --list-pages 1 \
  --max-items 10 \
  --workers 4 \
  --storage both
```

自动抓取某个朝代全部分页：

```bash
python main.py \
  --dynasty 唐代 \
  --crawl-all-pages \
  --workers 4 \
  --storage both \
  --export-json data/output/runs/tang_all.json
```

批量抓取多个作者，并按作者分组导出：

```bash
python main.py \
  --author 李白 \
  --author 杜甫 \
  --author-file examples/authors.txt \
  --crawl-all-pages \
  --workers 2 \
  --storage sqlite \
  --sqlite-path data/output/multi_author.db \
  --checkpoint-path data/checkpoints/multi_author.db \
  --export-json data/output/runs/multi_author.json \
  --export-author-dir data/output/runs/by_author
```

按作者文件批量抓取：

```bash
python main.py \
  --author-file examples/authors.txt \
  --list-pages 1 \
  --max-items 30 \
  --workers 2 \
  --storage sqlite \
  --export-json data/output/runs/authors_batch.json \
  --export-author-dir data/output/runs/authors_batch
```

自动发现古诗文网全部作者并批量抓取：

```bash
bash scripts/run_all_authors.sh
```

高效续跑作者抓取：

```bash
bash scripts/run_selected_authors.sh
```

按朝代/作者/tag 走独立全量目录 `data_full/`：

```bash
bash scripts/run_full_volume.sh --dynasty 唐代 --crawl-all-pages
```

或：

```bash
bash scripts/run_full_volume.sh --author 李白 --crawl-all-pages
```

从现有 SQLite 单独导出快照：

```bash
bash scripts/export_selected_authors_snapshot.sh
```

如需覆盖默认路径或限速：

```bash
WORKERS=1 \
SLEEP_MIN=2 \
SLEEP_MAX=5 \
SQLITE_PATH=data/output/all_authors.db \
CHECKPOINT_PATH=data/checkpoints/all_authors.db \
EXPORT_JSON=data/output/runs/all_authors.json \
EXPORT_AUTHOR_DIR=data/output/runs/by_author_all \
bash scripts/run_all_authors.sh
```

## 输出字段

```json
{
  "title": "",
  "author": "",
  "dynasty": "",
  "content": "",
  "annotation": "",
  "translation": "",
  "analysis": "",
  "source": []
}
```

## 输出位置

- JSON：`data/output/json_records/*.json`
- 单次运行汇总 JSON：`data/output/runs/run_时间戳.json`
- 按作者拆分 JSON：`data/output/runs/by_author/*.json`
- SQLite：`data/output/poetry.db`
- 断点状态：`data/checkpoints/scheduler.db`
- 运行日志：`data/output/crawler.log`
- 训练集导出：`data/output/train.jsonl`

全量隔离目录：

- 作者全量默认写入：`data_full/output/selected_authors.db`
- 作者全量 checkpoint：`data_full/checkpoints/selected_authors.db`
- 作者全量日志：`data_full/output/crawler.log`
- 作者全量快照：`data_full/output/runs/selected_authors.json`
- 通用全量模式默认写入：`data_full/output/full_volume.db`
