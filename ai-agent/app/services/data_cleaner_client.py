from typing import Any
import httpx


class DataCleanerAPIError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Data Cleaner API error ({status_code}): {detail}")


class DataCleanerClient:
    """Async HTTP client for calling Data Cleaner backend endpoints with user JWT."""

    def __init__(self, base_url: str, timeout_seconds: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = httpx.Timeout(timeout_seconds)

    async def _request(
        self,
        method: str,
        path: str,
        token: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.request(method, url, headers=headers, params=params)
        except httpx.TimeoutException as exc:
            raise DataCleanerAPIError(504, "Hết thời gian chờ khi kết nối tới Data Cleaner API.") from exc
        except httpx.RequestError as exc:
            raise DataCleanerAPIError(502, f"Không thể kết nối tới Data Cleaner API: {exc}") from exc

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            raise DataCleanerAPIError(response.status_code, detail)

        return response.json()

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict) and "detail" in payload:
                return str(payload["detail"])
        except ValueError:
            pass
        return response.text or f"HTTP {response.status_code}"

    async def get_processing_job(self, job_id: int, token: str) -> dict[str, Any]:
        return await self._request("GET", f"/processing-jobs/{job_id}", token=token)

    async def get_quality_report(
        self,
        job_id: int,
        token: str,
        offset: int = 0,
        limit: int = 25,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/analysis/cleaned-files/{job_id}/quality",
            token=token,
            params={"offset": offset, "limit": limit, "format": "json"},
        )

    async def get_column_statistics(self, job_id: int, token: str) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/analysis/cleaned-files/{job_id}/statistics",
            token=token,
        )

    async def get_column_comparison(
        self,
        job_id: int,
        x_column_id: int,
        y_column_id: int,
        token: str,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/analysis/cleaned-files/{job_id}/comparison",
            token=token,
            params={"x": x_column_id, "y": y_column_id},
        )

    async def download_cleaned_file(self, job_id: int, token: str) -> tuple[bytes, str]:
        url = f"{self.base_url}/processing-jobs/{job_id}/output"
        headers = {"Authorization": f"Bearer {token}"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.TimeoutException as exc:
            raise DataCleanerAPIError(504, "Hết thời gian chờ khi tải tệp đã làm sạch.") from exc
        except httpx.RequestError as exc:
            raise DataCleanerAPIError(502, f"Không thể kết nối tới Data Cleaner API: {exc}") from exc

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            raise DataCleanerAPIError(response.status_code, detail)

        disposition = response.headers.get("content-disposition", "")
        filename = "cleaned.csv"
        if "filename=" in disposition:
            filename = disposition.split("filename=")[-1].strip().strip('"')
        return response.content, filename
