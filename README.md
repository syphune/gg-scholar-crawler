# scholar-crawler

Crawler Google Scholar bằng Playwright để lấy metadata bài báo, hỗ trợ tải PDF khi có link công khai, lưu artifact theo từng run, và có thể resume.

## Yêu cầu

- Python `>= 3.11`
- Playwright browser runtime

## Cài đặt

Tạo môi trường ảo và cài package:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
python -m playwright install
```

## Chạy nhanh

Ví dụ chạy headful với 5 kết quả:

```bash
.venv/bin/python -m scholar_crawler.cli \
  --query '("digital learning materials" OR "digital learning tools" OR "e-courseware" OR "digital learning resources" OR "e-learning materials" OR "electronic learning materials" OR "online learning resources" OR "học liệu số" OR "học liệu điện tử") AND ("education" OR "giáo dục")' \
  --limit 5 \
  --format both \
  --output-dir runs/demo \
  --headful
```

## CLI

Lệnh tổng quát:

```bash
.venv/bin/python -m scholar_crawler.cli --query 'your query' --limit 20
```

Các tham số chính:

- `--query`: query Google Scholar. Có thể truyền nhiều lần.
- `--limit`: số kết quả cần lấy cho mỗi query. Hợp lệ từ `1` đến `100`.
- `--skip`: bỏ qua N kết quả đầu, rồi mới bắt đầu crawl.
- `--output-dir`: thư mục gốc để lưu artifact của run.
- `--resume`: resume từ `state.json` trong thư mục output đã có.
- `--headful`: mở browser thật. Đây là mặc định.
- `--headless`: chạy ẩn browser.
- `--manual-observe`: tạm dừng trước các click nhạy cảm để quan sát trong terminal.
- `--format`: `jsonl`, `csv`, hoặc `both`.
## Ví dụ hay dùng

Lấy 20 bài đầu:

```bash
.venv/bin/python -m scholar_crawler.cli \
  --query '"digital learning resources" AND education' \
  --limit 20 \
  --output-dir runs/limit-20 \
  --headful
```

Bỏ qua 11 bài đầu, rồi lấy 20 bài tiếp theo:

```bash
.venv/bin/python -m scholar_crawler.cli \
  --query '("digital learning materials" OR "digital learning resources") AND ("education" OR "giáo dục")' \
  --skip 11 \
  --limit 20 \
  --output-dir runs/skip-11-limit-20 \
  --headful
```

Resume một run đang dở:

```bash
.venv/bin/python -m scholar_crawler.cli \
  --query '"digital learning resources" AND education' \
  --limit 20 \
  --output-dir runs/skip-11-limit-20/20260324T140858Z-136ce434 \
  --resume \
  --headful
```

Chạy nhiều query:

```bash
.venv/bin/python -m scholar_crawler.cli \
  --query '"digital learning resources" AND education' \
  --query '"e-learning materials" AND education' \
  --limit 10 \
  --output-dir runs/multi-query
```

## Cách `skip` và phân trang hoạt động

- Google Scholar hiển thị `10` kết quả mỗi trang.
- `start=0` là trang 1.
- `start=10` là trang 2.
- `start=20` là trang 3.

Ví dụ:

- `--skip 1 --limit 5`: bỏ kết quả đầu tiên, lấy từ kết quả số 2 đến số 6.
- `--skip 10 --limit 5`: bỏ trang đầu, bắt đầu từ kết quả số 11.
- `--skip 11 --limit 20`: bỏ 11 kết quả đầu, lấy từ kết quả số 12 trở đi, và tự qua trang tiếp theo nếu chưa đủ `20`.

## Output

Mỗi lần chạy tạo một thư mục job riêng:

```text
runs/
  demo/
    20260324T125344Z-eb1fcabb/
      audit.jsonl
      results.csv
      results.jsonl
      state.json
      pdfs/
```

Các file chính:

- `results.csv`: kết quả dạng CSV
- `results.jsonl`: kết quả dạng JSONL
- `audit.jsonl`: log sự kiện theo từng bước crawl
- `state.json`: trạng thái để resume
- `pdfs/`: các file PDF tải được

## Ý nghĩa status cuối run

- `completed`: đã đạt `limit`
- `partial`: crawl được một phần nhưng chưa đạt `limit`
- `blocked`: bị chặn hoặc gặp lỗi có tính recoverable
- `failed`: lỗi không recover được

## Một số lưu ý thực tế

- Không phải link nào trên Scholar cũng tải được PDF thật.
- Nhiều publisher sẽ trả `403`, `404`, hoặc HTML trung gian thay vì PDF.
- Run vẫn tiếp tục khi một record tải PDF fail hoặc không có PDF.
- Headful thường ổn định hơn headless với Google Scholar.

## Chạy test

```bash
pytest
ruff check src tests
```

## Entry point

Sau khi cài `pip install -e .`, có thể chạy bằng script:

```bash
scholar-crawler --query '"digital learning resources" AND education' --limit 5
```
