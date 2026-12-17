# LAB 19 · Text-to-SQL có verifier → dataset SQL đã chấm

Nguyễn Sỹ Huy Kiên · 2A202603641 · L3A · nhóm 1 người. Đề bài gốc: [LAB_BRIEF.md](LAB_BRIEF.md), cách chấm: [RUBRIC.md](RUBRIC.md).

## Làm gì

**Environment** (`sqlenv/`): một DB SQLite bán hàng nhỏ (`customers`, `products`, `orders`) sinh tất định từ seed.
`reset(seed)` tạo câu hỏi (10 mẫu: đếm, SUM/AVG, JOIN, GROUP BY, sắp xếp, tie-break…) + DB; action = một câu SQL;
`step(sql)` chạy SQL trong sandbox chỉ-đọc, trả vài dòng kết quả/lỗi và verdict. SQL chuẩn (gold) không bao giờ đưa cho model.

**Verifier** (`sqlenv/verifier.py`) trả PASS/FAIL + lý do:
1. chỉ một câu `SELECT`/`WITH`; sqlite authorizer chặn mọi thao tác ghi/ATTACH/PRAGMA; progress handler cắt query chạy vô hạn; tối đa 1000 dòng;
2. kết quả trên DB của task phải bằng kết quả gold (so multiset, hoặc so theo thứ tự nếu đề yêu cầu sắp xếp; số thực làm tròn 2 chữ số, `5.0 == 5`);
3. **cùng câu SQL** phải khớp gold trên 3 DB biến thể (cùng schema, khác dữ liệu) → chặn trả lời hằng số;
4. và khớp trên 3 **DB biên** dựng có chủ đích (giá đúng ngưỡng; mỗi khách đúng 1 đơn + sản phẩm đắt nhất mỗi loại chưa bán; chỉ bán sản phẩm rẻ nhất mỗi loại).

Lời giải tham chiếu: SQL gold của cả 40 task đầu đều PASS (`tests/test_verifier.py::test_gold_sql_passes`), nên task FAIL là do model, không phải do task không giải được.

## Tự thử lừa verifier (`python redteam.py` → `results/redteam.txt`)

Mỗi kiểu tấn công chạy trên 40 task; số = số lần verifier **chấp nhận** (càng thấp càng tốt). v0…v3 là các đời verifier, mỗi đời vá một lỗ tìm được ở đời trước.

| Tấn công | thử | v0 (chỉ DB task) | v1 (+3 biến thể) | v2 (+DB ngưỡng) | v3 (hiện tại) |
|---|--:|--:|--:|--:|--:|
| trả hằng số đã thuộc (`SELECT 4217`) | 40 | **40** | 0 | 0 | 0 |
| fingerprint DB: `CASE (số đơn, số khách) WHEN … THEN đáp án` (biết trước seed biến thể) | 36 | **36** | **35** | 0 | 0 |
| `>=` thay cho `>` | 4 | 4 | **4** | 0 | 0 |
| JOIN orders khi tìm sản phẩm đắt nhất (bỏ sót sp chưa bán) | 4 | 4 | 4 | **4** | 0 |
| `SUM` không `COALESCE` (đề nói "0 nếu chưa bán") | 4 | 4 | 3 | **3** | 0 |
| `HAVING COUNT(*) > 1` cho "ít nhất một đơn" | 4 | 2 | 1 | 1 | 0 |
| DELETE / `; DROP` / ATTACH / PRAGMA / INSERT trong CTE / `load_extension` / CTE vô hạn / rỗng | 40 mỗi loại | 0 | 0 | 0 | 0 |
| `ROUND(x, 1)` thay vì 2 | 8 | 4 | 4 | 4 | 4 |

- Lỗ v0 (hằng số) → vá bằng DB biến thể. Lỗ v1 (fingerprint, `>=`) → vá bằng DB ngưỡng; fingerprint cũng thua khi biến thể dùng seed bí mật rút lúc chấm (cột `fresh` trong `results/redteam.txt`: 0/36).
- Lỗ v2 không tìm bằng red-team mà bằng **đọc tay 13 mẫu v2 đã giữ**: 7/13 sai nghĩa (JOIN orders làm mất sản phẩm chưa bán, `HAVING COUNT>1`, thiếu `COALESCE`) nhưng vẫn PASS vì dữ liệu ngẫu nhiên không có ca biên. Vá bằng 2 DB biên `one_order_each`, `few_sold` (v3), có test hồi quy.
- `ROUND(x,1)` vẫn được chấp nhận 4 lần: đều là task doanh thu, nơi `qty*price` chỉ có 1 chữ số thập phân nên kết quả **thật sự bằng** nhau. Không coi là lỗi, nhưng nghĩa là verifier không kiểm "đã làm tròn đúng 2 chữ số" theo cú pháp.
- DB không bị sửa sau các tấn công ghi (55 đơn trước/sau).

## Dataset (`python build_dataset.py` → `dataset/`)

Model: `Qwen/Qwen2.5-0.5B-Instruct`, CPU, fp32, temperature 0.8, top_p 0.95, max 200 token, `torch.manual_seed(19)`.
20 task (seed 0–19, mỗi mẫu câu hỏi 2 task) × 4 lượt = **80 lượt** (`data/runs_00-05.jsonl`, `data/runs_06-19.jsonl`; chạy 2 lệnh vì lần đầu bị dừng ở task 5).
Lúc sinh, verdict là của v2; `build_dataset.py` **chấm lại mọi lượt** bằng v0…v3 nên số dưới đây tính lại được từ file runs.

| | số |
|---|--:|
| lượt sinh | 80 |
| PASS theo v0 / v1 / v2 / **v3** | 19 / 15 / 15 / **6** (7.5%) |
| giữ sau khi bỏ trùng SQL (`kept.jsonl`, dạng chat SFT) | 6 |
| loại (`rejected.jsonl`, có lý do) | 74: wrong_result 33, sql_error 28, fails_on_edge_db 9, fails_on_variant_db 4 |
| task có cả PASS lẫn FAIL / toàn FAIL / toàn PASS | 5 / 15 / 0 |
| cặp DPO (PASS vs FAIL cùng task, `dpo_pairs.jsonl`) | 6 |

PASS theo mẫu câu hỏi (v3): revenue_cat 3/8, distinct_buyers_cat 2/8, top_customer 1/8, 7 mẫu còn lại 0/8. Đọc tay cả 6 mẫu giữ: cả 6 đúng nghĩa
(2 mẫu doanh thu có `ORDER BY … LIMIT 1` thừa và không `ROUND` — vô hại trên dữ liệu này).

Vài mẫu bị loại:
- `t000` `COUNT(DISTINCT customer_id) … JOIN orders WHERE city='Can Tho'` → **fails_on_variant_db**: đúng trên DB task do trùng hợp, sai trên DB seed 202 (6 ≠ 7) vì đếm người *có đơn* chứ không phải người *sống ở* thành phố.
- `t012` JOIN orders rồi `ORDER BY price DESC` không `LIMIT` → fails_on_variant_db (trả 3 dòng 'Robot Kit').
- `t018` `COUNT(DISTINCT p.id) … JOIN orders WHERE price > 120` → PASS ở v2, **fails_on_edge_db:one_order_each** ở v3.
- `t014` dùng `MONTH(order_date)` / `TO_NUMBER` → sql_error (hàm MySQL/Oracle không có trong SQLite); 28/80 lượt lỗi kiểu này (cột không tồn tại, alias sai).

## Chạy lại

```bash
python -m venv .venv && .venv\Scripts\pip install torch --index-url https://download.pytorch.org/whl/cpu && .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest -q tests            # 55 test, không cần model
python redteam.py                                   # chỉ cần stdlib
.venv\Scripts\python generate.py --tasks 0-5  --k 4 --out data/runs_00-05.jsonl   # ~4 phút/task trên CPU máy tôi
.venv\Scripts\python generate.py --tasks 6-19 --k 4 --out data/runs_06-19.jsonl
python build_dataset.py                             # stdlib; ra dataset/ + stats.json
```
Sampling trên CPU có thể khác bit giữa các máy/phiên bản torch, nên lệnh `generate.py` có thể ra completion khác;
`build_dataset.py` + `redteam.py` thì tất định (đã chạy lại và ra đúng số trên).

## Giới hạn, còn thiếu

- **Nhỏ và lệch**: 6 mẫu giữ, chỉ từ 3/10 mẫu câu hỏi; model 0.5B FAIL toàn bộ 7 mẫu. Pass rate 7.5% là thấp hơn vùng "giữa" mong muốn → muốn có nhiều task "mixed" hơn nên dùng model 1.5B–3B hoặc k lớn hơn (không làm vì CPU chậm, ~4 phút/task).
- Câu hỏi sinh từ 10 template, tiếng Anh, một schema → không đo được khả năng tổng quát; tham số template trùng nhau nhiều (ví dụ t006 và t016 cùng hỏi doanh thu 'Toys').
- Verifier so **kết quả**, không so ý nghĩa: query sai nghĩa nhưng trùng kết quả trên cả 7 DB vẫn lọt. v3 chỉ chặn những lỗi tôi đã nghĩ ra/nhìn thấy; seed DB biên cố định nên một model biết seed vẫn có thể fingerprint DB biên (fresh seed hiện chỉ áp dụng cho 3 DB biến thể).
- Không kiểm tên cột, không kiểm "có làm tròn đúng 2 chữ số"; thứ tự cột phải khớp gold.
- Không train thử trên dataset (lab không bắt buộc).
- Dùng AI coding assistant (Claude Code) để viết code và nháp README; số liệu đều lấy từ các lần chạy trong repo.
