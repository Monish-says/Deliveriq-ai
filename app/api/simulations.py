"""Interactive delivery simulation endpoints (CRUD, control, dynamic events, SSE stream)."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.ml.inference import ModelUnavailableError, get_inference_service
from app.schemas.simulation import (
    SimulationControlRequest,
    SimulationCreateRequest,
    SimulationEventRequest,
    SimulationStateResponse,
)
from app.simulation.engine import get_simulation_store

router = APIRouter(prefix="/api/v1/simulations", tags=["Delivery Simulation"])


@router.post("", response_model=SimulationStateResponse, status_code=status.HTTP_201_CREATED)
def create_simulation(req: SimulationCreateRequest) -> SimulationStateResponse:
    """Create a reproducible simulation seeded by the ML prediction model."""
    infer = get_inference_service()
    try:
        pred = infer.predict(req.prediction_input)
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    store = get_simulation_store()
    return store.create(
        req=req,
        ml_predicted_duration_min=pred.predicted_delivery_time_min,
        model_version=pred.model_version,
    )


@router.get("/{simulation_id}", response_model=SimulationStateResponse)
def get_simulation(simulation_id: str) -> SimulationStateResponse:
    state = get_simulation_store().get(simulation_id)
    if state is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Simulation '{simulation_id}' not found.")
    return state


@router.post("/{simulation_id}/control", response_model=SimulationStateResponse)
def control_simulation(simulation_id: str, ctrl: SimulationControlRequest) -> SimulationStateResponse:
    state = get_simulation_store().control(simulation_id, ctrl)
    if state is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Simulation '{simulation_id}' not found.")
    return state


@router.post("/{simulation_id}/events", response_model=SimulationStateResponse)
def inject_simulation_event(simulation_id: str, ev: SimulationEventRequest) -> SimulationStateResponse:
    state = get_simulation_store().inject_event(simulation_id, ev)
    if state is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Simulation '{simulation_id}' not found.")
    return state


@router.get("/{simulation_id}/stream")
async def stream_simulation(simulation_id: str) -> StreamingResponse:
    """Server-Sent Events stream for live simulation updates."""
    store = get_simulation_store()
    if store.get(simulation_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Simulation '{simulation_id}' not found.")

    async def _event_gen():
        while True:
            state = store.get(simulation_id)
            if state is None:
                break
            yield f"data: {json.dumps(state.model_dump(mode='json'))}\n\n"
            if state.status in {"completed", "paused", "ready"}:
                break
            await asyncio.sleep(0.4)

    return StreamingResponse(_event_gen(), media_type="text/event-stream")
