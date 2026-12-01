from fastapi import Depends, FastAPI, HTTPException

from app.agents.execution_agent import ExecutionAgent
from app.agents.planner_agent import PlannerAgent
from app.config import Settings, get_settings
from app.llm.gemini_client import GeminiClient, GeminiUnavailableError
from app.schemas import (
    ExecuteRequest,
    ExecuteResponse,
    HealthResponse,
    PlanRequest,
    WorkflowPlan,
)
from app.security import SecurityValidationError


def create_app(
    settings: Settings | None = None,
    gemini_client: GeminiClient | None = None,
) -> FastAPI:
    """Create and configure the AutoFlow AI FastAPI application."""
    app_settings = settings or get_settings()
    app = FastAPI(
        title="AutoFlow AI Service",
        version="1.0.0",
        description="Dual-Agent LangGraph AI Microservice (Planner + Deterministic Pandas Executor)",
    )

    llm_client = gemini_client or GeminiClient(app_settings)
    app.state.settings = app_settings
    app.state.gemini_client = llm_client

    def get_planner() -> PlannerAgent:
        return PlannerAgent(gemini_client=app.state.gemini_client)

    def get_executor() -> ExecutionAgent:
        return ExecutionAgent(
            settings=app.state.settings,
            gemini_client=app.state.gemini_client,
        )

    @app.get("/ai/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="autoflow-ai-service",
            model=app.state.settings.GEMINI_MODEL,
            gemini_configured=app.state.settings.is_gemini_configured,
            agents=["planner_agent", "execution_validation_agent"],
        )

    @app.post("/ai/plan", response_model=WorkflowPlan)
    async def generate_plan(
        payload: PlanRequest,
        planner: PlannerAgent = Depends(get_planner),
    ) -> WorkflowPlan:
        try:
            return planner.run(payload)
        except GeminiUnavailableError as exc:
            raise HTTPException(status_code=503, detail=exc.message) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Planner execution error: {exc}"
            ) from exc

    @app.post("/ai/execute", response_model=ExecuteResponse)
    async def execute_workflow(
        payload: ExecuteRequest,
        executor: ExecutionAgent = Depends(get_executor),
    ) -> ExecuteResponse:
        try:
            return executor.run(payload)
        except SecurityValidationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Execution engine error: {exc}"
            ) from exc

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host=cfg.HOST, port=cfg.PORT, reload=False)
