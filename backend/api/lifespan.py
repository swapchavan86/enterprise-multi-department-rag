"""FastAPI application startup and shutdown lifecycle."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool


def _promotion_reconciliation_loop(app: FastAPI):
    async def reconcile():
        while True:
            await asyncio.sleep(
                app.state.settings.INGESTION_PROMOTION_RECONCILE_INTERVAL_SECONDS
            )
            try:
                await run_in_threadpool(
                    app.state.ingestion_service.reconcile_pending_promotions,
                    100,
                )
            except Exception:
                app.state.logger.exception("promotion_reconciliation_cycle_failed")

    return reconcile()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.ready = False
    await run_in_threadpool(app.state.ingestion_service.ensure_container)
    app.state.create_or_update_index()
    if app.state.queue_service:
        app.state.queue_service.ensure_queue()
    await run_in_threadpool(
        app.state.ingestion_service.reconcile_pending_promotions,
        100,
    )
    app.state.promotion_reconciliation_task = asyncio.create_task(
        _promotion_reconciliation_loop(app)
    )
    app.state.ready = True
    try:
        yield
    finally:
        task = getattr(app.state, "promotion_reconciliation_task", None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
