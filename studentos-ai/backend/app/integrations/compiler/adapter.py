from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.integrations.ai.adapter import IntegrationNotConfiguredError

# Verified OnlineCompiler.io language runtime IDs (configurable/overridable via DB programming_languages.compiler_id)
DEFAULT_ONLINECOMPILER_MAP: dict[str, str] = {
    "python": "python-3.14",
    "c": "gcc-15",
    "cpp": "g++-15",
    "java": "openjdk-25",
    "javascript": "nodejs-24",
    "sql": "sqlite-3",
}

DEFAULT_JUDGE0_MAP: dict[str, int] = {
    "c": 50,
    "cpp": 54,
    "java": 62,
    "python": 71,
    "javascript": 63,
    "sql": 82,
}


@dataclass
class ExecutionResult:
    stdout: str
    stderr: str
    compile_output: str
    status: str  # Accepted | Compilation Error | Runtime Error | Time Limit Exceeded | Internal Error | Not Supported
    exit_code: Optional[int]
    execution_time_ms: Optional[float]
    provider: str


class CompilerAdapter:
    """
    Secure remote code execution adapter.
    NEVER executes arbitrary student code inside the FastAPI process.
    Primary provider: OnlineCompiler.io (POST /api/run-code-sync/)
    Future/Judging provider: Judge0 CE
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_configured(self) -> bool:
        return self.settings.compiler_configured

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.settings.compiler_provider,
            "configured": self.is_configured,
            "supports_hidden_test_judging": self.is_configured,
            "supported_languages": list(DEFAULT_ONLINECOMPILER_MAP.keys()),
            "note": (
                "Connected to remote sandboxed compiler."
                if self.is_configured
                else "Set COMPILER_API_KEY in backend/.env (free tier available at https://api.onlinecompiler.io/compilers/api-keys/)."
            ),
        }

    async def run(
        self,
        language: str,
        code: str,
        stdin: str = "",
        time_limit_seconds: int = 10,
        compiler_override: Optional[str] = None,
    ) -> ExecutionResult:
        lang = language.lower().strip()
        if lang in ("html", "css"):
            return ExecutionResult(
                stdout="",
                stderr="",
                compile_output="",
                status="Not Supported",
                exit_code=None,
                execution_time_ms=0.0,
                provider="browser-preview",
            )

        provider = self.settings.compiler_provider.lower()
        if not self.is_configured:
            raise IntegrationNotConfiguredError(
                f"Compiler provider '{provider}' is not configured. Set COMPILER_API_KEY (or JUDGE0_BASE_URL) in backend/.env."
            )

        if provider == "onlinecompiler":
            return await self._run_onlinecompiler(lang, code, stdin, time_limit_seconds, compiler_override)
        if provider == "judge0":
            return await self._run_judge0(lang, code, stdin, time_limit_seconds)

        raise IntegrationNotConfiguredError(f"Unsupported COMPILER_PROVIDER: {provider}")

    async def _run_onlinecompiler(
        self,
        lang: str,
        code: str,
        stdin: str,
        time_limit_seconds: int,
        compiler_override: Optional[str] = None,
    ) -> ExecutionResult:
        compiler_id = compiler_override or DEFAULT_ONLINECOMPILER_MAP.get(lang)
        if not compiler_id:
            return ExecutionResult(
                stdout="",
                stderr=f"Language '{lang}' is not supported by the configured OnlineCompiler.io runtime map.",
                compile_output="",
                status="Not Supported",
                exit_code=None,
                execution_time_ms=None,
                provider="onlinecompiler",
            )

        url = f"{self.settings.onlinecompiler_base_url.rstrip('/')}/api/run-code-sync/"
        headers = {
            "Authorization": self.settings.compiler_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "compiler": compiler_id,
            "code": code,
            "input": stdin or "",
            "time_limit": min(max(time_limit_seconds, 1), 30),
        }

        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(time_limit_seconds + 15)) as client:
                resp = await client.post(url, headers=headers, json=payload)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
        except httpx.TimeoutException:
            return ExecutionResult(
                stdout="",
                stderr="Execution timed out while waiting for the compiler service.",
                compile_output="",
                status="Time Limit Exceeded",
                exit_code=None,
                execution_time_ms=float(time_limit_seconds * 1000),
                provider="onlinecompiler",
            )
        except httpx.HTTPError as exc:
            return ExecutionResult(
                stdout="",
                stderr=f"Compiler service unreachable: {exc}",
                compile_output="",
                status="Internal Error",
                exit_code=None,
                execution_time_ms=None,
                provider="onlinecompiler",
            )

        if resp.status_code == 429:
            return ExecutionResult(
                stdout="",
                stderr="Compiler rate limit reached. Please retry shortly.",
                compile_output="",
                status="Internal Error",
                exit_code=None,
                execution_time_ms=elapsed_ms,
                provider="onlinecompiler",
            )
        if resp.status_code >= 400:
            return ExecutionResult(
                stdout="",
                stderr=f"Compiler API error ({resp.status_code}): {resp.text[:400]}",
                compile_output="",
                status="Internal Error",
                exit_code=resp.status_code,
                execution_time_ms=elapsed_ms,
                provider="onlinecompiler",
            )

        data = resp.json()
        stdout = str(data.get("output") or data.get("stdout") or "")
        stderr = str(data.get("error") or data.get("stderr") or "")
        raw_status = str(data.get("status") or "").lower()
        exit_code = data.get("exit_code")
        exec_time = data.get("time")

        if "timeout" in raw_status or "time limit" in stderr.lower():
            status = "Time Limit Exceeded"
        elif "compil" in raw_status or ("error:" in stderr.lower() and lang in ("c", "cpp", "java")):
            status = "Compilation Error"
        elif stderr and exit_code not in (0, None):
            status = "Runtime Error"
        elif raw_status in ("error", "failed") or (exit_code not in (0, None)):
            status = "Runtime Error"
        else:
            status = "Accepted"

        return ExecutionResult(
            stdout=stdout,
            stderr=stderr,
            compile_output=stderr if status == "Compilation Error" else "",
            status=status,
            exit_code=exit_code if isinstance(exit_code, int) else (0 if status == "Accepted" else 1),
            execution_time_ms=float(exec_time) * 1000.0 if isinstance(exec_time, (int, float)) else elapsed_ms,
            provider="onlinecompiler",
        )

    async def _run_judge0(
        self, lang: str, code: str, stdin: str, time_limit_seconds: int
    ) -> ExecutionResult:
        lang_id = DEFAULT_JUDGE0_MAP.get(lang)
        if not lang_id:
            return ExecutionResult(
                stdout="",
                stderr=f"Language '{lang}' is not mapped for Judge0 CE.",
                compile_output="",
                status="Not Supported",
                exit_code=None,
                execution_time_ms=None,
                provider="judge0",
            )

        base = self.settings.judge0_base_url.rstrip("/")
        headers = {"Content-Type": "application/json"}
        if self.settings.judge0_api_key:
            headers["X-Auth-Token"] = self.settings.judge0_api_key

        async with httpx.AsyncClient(timeout=float(time_limit_seconds + 15)) as client:
            resp = await client.post(
                f"{base}/submissions?base64_encoded=false&wait=true",
                headers=headers,
                json={
                    "language_id": lang_id,
                    "source_code": code,
                    "stdin": stdin or "",
                    "cpu_time_limit": min(max(time_limit_seconds, 1), 15),
                },
            )
            resp.raise_for_status()
            data = resp.json()

        status_desc = str((data.get("status") or {}).get("description") or "Internal Error")
        if status_desc == "Accepted":
            mapped = "Accepted"
        elif "Compilation" in status_desc:
            mapped = "Compilation Error"
        elif "Time Limit" in status_desc:
            mapped = "Time Limit Exceeded"
        elif "Memory Limit" in status_desc:
            mapped = "Memory Limit Exceeded"
        elif "Runtime" in status_desc:
            mapped = "Runtime Error"
        else:
            mapped = status_desc

        t_str = data.get("time")
        t_ms = float(t_str) * 1000.0 if t_str is not None else None
        return ExecutionResult(
            stdout=str(data.get("stdout") or ""),
            stderr=str(data.get("stderr") or ""),
            compile_output=str(data.get("compile_output") or ""),
            status=mapped,
            exit_code=data.get("exit_code"),
            execution_time_ms=t_ms,
            provider="judge0",
        )


compiler_adapter = CompilerAdapter()
