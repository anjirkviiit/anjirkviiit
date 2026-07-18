from typing import Any

import httpx


class APIError(RuntimeError):
    pass


class SalonProAPI:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=20)
        self.token: str | None = None

    def login(self, email: str, password: str) -> dict[str, Any]:
        response = self._client.post(
            f"{self.base_url}/auth/token",
            data={"username": email, "password": password},
        )
        data = self._handle(response)
        self.token = data["access_token"]
        return data

    def get(self, path: str, **params: Any) -> Any:
        return self._handle(
            self._client.get(
                f"{self.base_url}{path}", params=params, headers=self._headers()
            )
        )

    def post(self, path: str, payload: dict[str, Any]) -> Any:
        return self._handle(
            self._client.post(
                f"{self.base_url}{path}", json=payload, headers=self._headers()
            )
        )

    def patch(self, path: str, payload: dict[str, Any]) -> Any:
        return self._handle(
            self._client.patch(
                f"{self.base_url}{path}", json=payload, headers=self._headers()
            )
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @staticmethod
    def _handle(response: httpx.Response) -> Any:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise APIError(str(detail)) from exc
        return response.json()
