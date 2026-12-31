from typing import Any

from google.genai import types

from app.services.data_cleaner_client import DataCleanerAPIError, DataCleanerClient
from app.services.ml_analyzer import load_dataframe, query_dataframe, run_ml_deep_analysis


def build_tool_declarations() -> list[types.Tool]:
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="get_processing_job",
                    description="Lấy thông tin tổng quan về job làm sạch dữ liệu (trạng thái, quy tắc đã áp dụng, tệp đầu ra).",
                    parameters=types.Schema(type=types.Type.OBJECT, properties={}),
                ),
                types.FunctionDeclaration(
                    name="get_quality_report",
                    description="Lấy báo cáo chất lượng dữ liệu của tệp nguồn trước khi làm sạch (quality_issues và suspicious_records).",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "offset": types.Schema(type=types.Type.INTEGER, description="Vị trí bắt đầu phân trang (mặc định 0)."),
                            "limit": types.Schema(type=types.Type.INTEGER, description="Số bản ghi đáng ngờ tối đa (1–100, mặc định 25)."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_column_statistics",
                    description="Lấy danh sách cột (kèm column_id, column_name) và thống kê chi tiết từng cột của tệp đã làm sạch.",
                    parameters=types.Schema(type=types.Type.OBJECT, properties={}),
                ),
                types.FunctionDeclaration(
                    name="compare_two_columns",
                    description="Lấy dữ liệu biểu đồ so sánh hai cột X và Y của tệp đã làm sạch. Cần x_column_id và y_column_id khác nhau.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "x_column_id": types.Schema(type=types.Type.INTEGER, description="ID của cột X."),
                            "y_column_id": types.Schema(type=types.Type.INTEGER, description="ID của cột Y."),
                        },
                        required=["x_column_id", "y_column_id"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="run_ml_deep_analysis",
                    description="Tải tệp đã làm sạch và chạy mô hình ML IsolationForest phát hiện dòng bất thường đa biến, tương quan mạnh (|r| >= 0.6) và độ lệch phân bố.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "contamination": types.Schema(type=types.Type.NUMBER, description="Tỷ lệ bất thường kỳ vọng (0.01–0.2, mặc định 0.05)."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="query_cleaned_dataset",
                    description="Truy vấn trực tiếp trên bảng dữ liệu đã làm sạch bằng Pandas (lọc, group_by, sum/mean/count/min/max/median, Top-N).",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "group_by": types.Schema(type=types.Type.STRING, description="Tên cột gom nhóm (tùy chọn)."),
                            "metric_column": types.Schema(type=types.Type.STRING, description="Tên cột tính toán (tùy chọn)."),
                            "agg": types.Schema(type=types.Type.STRING, description="Hàm tổng hợp: count, sum, mean, min, max, median."),
                            "filter_column": types.Schema(type=types.Type.STRING, description="Tên cột lọc (tùy chọn)."),
                            "filter_value": types.Schema(type=types.Type.STRING, description="Giá trị lọc (tùy chọn)."),
                            "sort_desc": types.Schema(type=types.Type.BOOLEAN, description="Sắp xếp giảm dần (mặc định true)."),
                            "limit": types.Schema(type=types.Type.INTEGER, description="Số kết quả tối đa (1–50, mặc định 10)."),
                        },
                    ),
                ),
            ]
        )
    ]


async def execute_tool(
    data_cleaner: DataCleanerClient,
    tool_name: str,
    args: dict[str, Any],
    job_id: int,
    token: str,
) -> dict[str, Any]:
    try:
        if tool_name == "get_processing_job":
            return await data_cleaner.get_processing_job(job_id=job_id, token=token)
        if tool_name == "get_quality_report":
            offset = max(0, int(args.get("offset", 0)))
            limit = max(1, min(100, int(args.get("limit", 25))))
            return await data_cleaner.get_quality_report(job_id=job_id, token=token, offset=offset, limit=limit)
        if tool_name == "get_column_statistics":
            return await data_cleaner.get_column_statistics(job_id=job_id, token=token)
        if tool_name == "compare_two_columns":
            return await data_cleaner.get_column_comparison(
                job_id=job_id,
                x_column_id=int(args["x_column_id"]),
                y_column_id=int(args["y_column_id"]),
                token=token,
            )
        if tool_name == "run_ml_deep_analysis":
            content, filename = await data_cleaner.download_cleaned_file(job_id=job_id, token=token)
            df = load_dataframe(content, filename)
            return run_ml_deep_analysis(df, contamination=float(args.get("contamination", 0.05)))
        if tool_name == "query_cleaned_dataset":
            content, filename = await data_cleaner.download_cleaned_file(job_id=job_id, token=token)
            df = load_dataframe(content, filename)
            return query_dataframe(
                df,
                group_by=args.get("group_by"),
                metric_column=args.get("metric_column"),
                agg=str(args.get("agg", "count")),
                filter_column=args.get("filter_column"),
                filter_value=args.get("filter_value"),
                sort_desc=bool(args.get("sort_desc", True)),
                limit=int(args.get("limit", 10)),
            )
        return {"error": f"Công cụ không được hỗ trợ: {tool_name}"}
    except DataCleanerAPIError as exc:
        return {"error": exc.detail, "status_code": exc.status_code}
    except (KeyError, TypeError, ValueError) as exc:
        return {"error": f"Tham số công cụ không hợp lệ: {exc}"}
