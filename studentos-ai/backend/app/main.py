from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import analytics_admin, billing, career_portfolio, codelab, mentor_projects, shared, study
from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory
from app.services.entitlements import seed_subscription_plans
from app.services.seed_curriculum import seed_curriculum_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    if engine is not None:
        # In production PostgreSQL, prefer running Alembic migrations explicitly.
        # create_all ensures empty dev/test databases boot cleanly on first run.
        if engine.dialect.name == "sqlite":
            Base.metadata.create_all(bind=engine)
        factory = get_session_factory()
        if factory is not None:
            db = factory()
            try:
                seed_curriculum_if_empty(db)
                seed_subscription_plans(db)
            except Exception:
                # Tables may not be migrated yet on a brand-new Supabase DB
                db.rollback()
            finally:
                db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="StudentOS AI — Integrated AI-powered student operating system API.",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_v1_prefix
    app.include_router(shared.router, prefix=prefix)
    app.include_router(study.router, prefix=prefix)
    app.include_router(codelab.router, prefix=prefix)
    app.include_router(mentor_projects.router, prefix=prefix)
    app.include_router(career_portfolio.router, prefix=prefix)
    app.include_router(analytics_admin.router, prefix=prefix)
    app.include_router(billing.router, prefix=prefix)

    @app.get("/")
    def root():
        return {
            "name": settings.app_name,
            "docs": "/docs",
            "health": f"{prefix}/health",
        }

    return app


app = create_app()
