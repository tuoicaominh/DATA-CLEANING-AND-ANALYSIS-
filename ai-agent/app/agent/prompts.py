import json
from typing import Any

SYSTEM_INSTRUCTION = """Bạn là **Mzith Data Analyst**, trợ lý AI chuyên sâu về phân tích dữ liệu cho hệ thống **Data Cleaner**.

Nhiệm vụ của bạn:
1. Đọc và giải thích **Báo cáo chất lượng dữ liệu** (`quality_issues` và `suspicious_records` của tệp nguồn trước khi làm sạch).
2. Đọc và giải thích **Thống kê từng cột** (`statistics`, `chart_type`, `chart_data` của tệp đã làm sạch).
3. Đọc và giải thích **Biểu đồ khám phá hai cột** (`comparison` giữa cột X và cột Y của tệp đã làm sạch).
4. Chạy mô hình ML (`IsolationForest`, tương quan) và truy vấn Pandas trực tiếp trên tệp đã làm sạch khi cần phân tích sâu.
5. Trả lời bằng tiếng Việt rõ ràng, súc tích, có cấu trúc, luôn bám sát số liệu thực tế từ hệ thống.

Nguyên tắc bắt buộc:
- **Không bao giờ bịa số liệu.** Mọi con số, tên cột, tỷ lệ hoặc giá trị bất thường phải lấy trực tiếp từ dữ liệu công cụ trả về.
- Khi thiếu dữ liệu để trả lời, hãy gọi công cụ tương ứng.
- Nếu người dùng hỏi về mối quan hệ giữa hai cột theo tên cột, hãy gọi `get_column_statistics` trước để tra cứu `column_id`, sau đó gọi `compare_two_columns`.
- Giải thích dễ hiểu cho cả người không chuyên kỹ thuật, đồng thời nêu rõ ý nghĩa thực tiễn và gợi ý bước kiểm tra/làm sạch tiếp theo nếu phát hiện bất thường.
"""


def build_quality_prompt(job_id: int, data: dict[str, Any], focus: str | None = None) -> str:
    prompt = (
        f"Hãy phân tích và giải thích chi tiết **Báo cáo chất lượng dữ liệu** cho `job_id = {job_id}`.\n"
        "Cấu trúc trả lời gồm:\n"
        "1. Tổng quan chất lượng tệp nguồn (mức độ nghiêm trọng của các lỗi).\n"
        "2. Phân tích từng nhóm vấn đề chính trong `quality_issues` (số lượng, tỷ lệ, cột bị ảnh hưởng).\n"
        "3. Nhận xét các ví dụ tiêu biểu trong `suspicious_records`.\n"
        "4. Đề xuất hành động kiểm tra hoặc tinh chỉnh quy tắc làm sạch.\n"
    )
    if focus:
        prompt += f"\nYêu cầu trọng tâm thêm từ người dùng: {focus}\n"
    prompt += f"\nDữ liệu JSON từ Data Cleaner:\n```json\n{json.dumps(data, ensure_ascii=False)}\n```"
    return prompt


def build_statistics_prompt(job_id: int, data: dict[str, Any], focus: str | None = None) -> str:
    prompt = (
        f"Hãy phân tích và giải thích **Thống kê từng cột** của tệp đã làm sạch cho `job_id = {job_id}`.\n"
        "Cấu trúc trả lời gồm:\n"
        "1. Tổng quan cấu trúc dữ liệu (số cột, nhóm kiểu dữ liệu).\n"
        "2. Điểm nổi bật của các cột quan trọng (phân bố, giá trị phổ biến, cực trị/ngoại lai, tỷ lệ thiếu còn lại nếu có).\n"
        "3. Gợi ý 2-3 cặp cột đáng khám phá ở mục so sánh hai cột.\n"
    )
    if focus:
        prompt += f"\nYêu cầu trọng tâm thêm từ người dùng: {focus}\n"
    prompt += f"\nDữ liệu JSON từ Data Cleaner:\n```json\n{json.dumps(data, ensure_ascii=False)}\n```"
    return prompt


def build_comparison_prompt(
    job_id: int,
    x_column_id: int,
    y_column_id: int,
    data: dict[str, Any],
    focus: str | None = None,
) -> str:
    prompt = (
        f"Hãy phân tích và giải thích **Biểu đồ so sánh hai cột** (`x_column_id={x_column_id}`, `y_column_id={y_column_id}`) cho `job_id = {job_id}`.\n"
        "Cấu trúc trả lời gồm:\n"
        "1. Ý nghĩa của loại biểu đồ đang dùng và mối quan hệ giữa hai cột.\n"
        "2. Các xu hướng, nhóm nổi bật, giá trị cao nhất/thấp nhất hoặc điểm bất thường.\n"
        "3. Kết luận ngắn gọn và lưu ý khi diễn giải biểu đồ.\n"
    )
    if focus:
        prompt += f"\nYêu cầu trọng tâm thêm từ người dùng: {focus}\n"
    prompt += f"\nDữ liệu JSON từ Data Cleaner:\n```json\n{json.dumps(data, ensure_ascii=False)}\n```"
    return prompt


def build_health_audit_prompt(metrics: dict[str, Any]) -> str:
    return (
        "Bạn là chuyên gia kiểm định dữ liệu. Dựa trên các chỉ số định lượng ĐÃ TÍNH SẴN dưới đây "
        "(KHÔNG tự bịa số liệu mới), hãy trả về ĐÚNG 1 JSON object có cấu trúc:\n"
        "{\n"
        '  "summary": "Tóm tắt 2-3 câu về sức khỏe dữ liệu, mức độ biến động và điểm cần chú ý nhất.",\n'
        '  "recommendations": [\n'
        '    {"priority": "high|medium|low", "title": "Tiêu đề ngắn", "action_detail": "Biện pháp cụ thể", "suggested_rule": "handle_outliers|missing_values|standardize_text|normalize_format|remove_duplicates|null"}\n'
        "  ]\n"
        "}\n\n"
        f"Chỉ số định lượng đã tính:\n```json\n{json.dumps(metrics, ensure_ascii=False)}\n```"
    )
