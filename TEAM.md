# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm (`TenNhom`, không dấu, không khoảng trắng): `NguyenSyHuyKien`
- Lớp: `L3A`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): repo GitHub `devouring-blade/K5-L3A-Track3-DAY19-NguyenSyHuyKien-SyntheticDatasetLab` (README.md là bản một trang)
- Task nhóm chọn: Text-to-SQL trên một DB SQLite bán hàng nhỏ (10 mẫu câu hỏi); verifier chạy SQL trong sandbox chỉ-đọc và so kết quả với SQL chuẩn trên DB gốc + 3 DB biến thể + 1 DB biên

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Nguyễn Sỹ Huy Kiên | 2A202603641 | Environment, Verifier, Dataset và README (nhóm một người) |
|   2 |           |      |     |
|   3 |           |      |     |

## Cá nhân

Mỗi thành viên tự viết một mục bên dưới (chép mẫu, đổi tiêu đề thành họ tên không dấu và MSSV, ví dụ `## NguyenVanAn-20241234`).

## NguyenSyHuyKien-2A202603641

### Phần việc phụ trách

Cả hai phần (nhóm một người). Phần 1: `sqlenv/db.py`, `sqlenv/tasks.py`, `sqlenv/env.py`, `sqlenv/verifier.py`, `redteam.py`, `tests/test_verifier.py`. Phần 2: `generate.py`, `build_dataset.py`, `data/`, `dataset/`, `README.md`.

### Đóng góp cụ thể

Task: text-to-SQL trên DB SQLite bán hàng sinh từ seed, 10 mẫu câu hỏi. Verifier chạy SQL trong sandbox chỉ-đọc (authorizer + giới hạn lệnh + giới hạn dòng) rồi so kết quả với SQL gold trên DB của task, 3 DB biến thể và 3 DB biên.
Ca đã thử lừa: trả hằng số đã thuộc lọt verifier v0 40/40 → vá bằng DB biến thể (0/40); fingerprint DB bằng `CASE` theo số đơn/khách lọt v1 35/36, `>=` thay `>` lọt 4/4 → vá bằng DB có giá đúng ngưỡng (0). Đọc tay 13 mẫu v2 giữ lại thì 7 mẫu sai nghĩa (JOIN orders bỏ sót sản phẩm chưa bán, `HAVING COUNT>1`, thiếu `COALESCE`) → thêm 2 DB biên (v3), các ca này về 0.
Dataset: sinh 80 lượt (20 task × 4, Qwen2.5-0.5B-Instruct trên CPU), v3 giữ 6 (sau bỏ trùng), loại 74 kèm lý do (sai kết quả 33, lỗi SQL 28, sai trên DB biên 9, sai trên DB biến thể 4), 6 cặp DPO.
Dùng AI coding assistant (Claude Code) để viết code và nháp README; đã ghi trong README.

### Bằng chứng

- Số liệu: `dataset/stats.json`, tính lại bằng `python build_dataset.py` (tất định, chấm lại từ `data/runs_00-05.jsonl` + `data/runs_06-19.jsonl`).
- Red-team: `python redteam.py` → `results/redteam.txt`, `results/redteam.json`.
- Test: `.venv\Scripts\python -m pytest -q tests` → 55 passed.
- Chưa làm: chưa train thử trên dataset; lượt sinh đầu bị dừng ở task 5 nên chia làm 2 file runs (cùng cấu hình).
