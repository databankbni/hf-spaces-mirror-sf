# -*- coding: utf-8 -*-
"""
操作日志中间件
自动记录已认证用户的请求行为。
"""
import asyncio
import time
from typing import Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from db.database import get_database
from core.auth.schemas import UserWithAuth, OperationLog


class OperationLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        duration_ms = int((time.time() - start_time) * 1000)

        user: Optional[UserWithAuth] = getattr(request.state, "user", None)
        if user is None:
            return response

        # 异步写入日志，不阻塞响应
        asyncio.create_task(self._write_log(request, response, user, duration_ms))
        return response

    async def _write_log(self, request: Request, response, user: UserWithAuth, duration_ms: int):
        try:
            client_ip = self._get_client_ip(request)
            repo = get_database().auth_repository
            log = OperationLog(
                user_id=user.id,
                username=user.username,
                action=f"{request.method} {request.url.path}",
                method=request.method,
                path=request.url.path,
                query_params=str(request.query_params),
                client_ip=client_ip,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
            await repo.create_operation_log(log)
        except Exception:
            # 日志写入失败不应影响主请求
            pass

    @staticmethod
    def _get_client_ip(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else ""
