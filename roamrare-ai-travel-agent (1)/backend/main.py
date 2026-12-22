"""RoamRare public API. The web frontend contains no travel API implementation."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .intelligence import TravelIntelligence
from .models import (
    ActivityUpdate,
    Capabilities,
    ChatReply,
    ChatRequest,
    CreateTrip,
    Deleted,
    Destination,
    Health,
    PlaceRequest,
    Preferences,
    Recommendations,
    SavedList,
    SavedState,
    StyleUpdate,
    Trip,
    TripId,
    TripList,
    TripResponse,
)
from .planning import BY_ID, DESTINATIONS, ROOT
from .security import RateLimiter, RequestBoundary, browser_session
from .storage import Repository, StorageUnavailable

load_dotenv(ROOT / ".env", override=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    repository = Repository()
    app.state.repository = repository
    app.state.limiter = RateLimiter()
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(18.0, connect=5.0),
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
    ) as client:
        app.state.intelligence = TravelIntelligence(client)
        try:
            yield
        finally:
            await repository.close()


app = FastAPI(
    title="RoamRare Travel API",
    version="2.0.0",
    description=(
        "Discover Hidden Places. Travel Your Way.\n\nRoamRare's Python backend for destination discovery, "
        "personalized itineraries, and private travel collections. An HttpOnly cookie identifies this browser's collection. "
        "All monetary values are Indian rupees. Costs and crowd levels are planning estimates, never live booking quotes. "
        "AI-assisted responses are explicitly distinguished from curated fallbacks."
    ),
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
    swagger_ui_parameters={"defaultModelsExpandDepth": -1, "docExpansion": "list"},
    openapi_tags=[
        {"name": "Service", "description": "Service health and available integrations."},
        {
            "name": "Discovery",
            "description": "Explore the shared India catalog and get personalized recommendations.",
        },
        {
            "name": "My collection",
            "description": "Save places and manage itineraries in this browser's private collection.",
        },
        {"name": "Travel companion", "description": "Contextual guidance with a labeled offline fallback."},
    ],
)
app.add_middleware(RequestBoundary)
router = APIRouter(prefix="/api")
Session = Annotated[str, Depends(browser_session)]


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    issue = exc.errors()[0]
    location = ".".join(str(v) for v in issue.get("loc", ()) if v != "body")
    return JSONResponse(
        {
            "error": f"{location + ': ' if location else ''}{issue.get('msg', 'Please check your trip details.')}"
        },
        status_code=422,
    )


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(StorageUnavailable)
async def db_error(request: Request, exc: StorageUnavailable):
    return JSONResponse(
        {"error": "Your travel collection is temporarily unavailable. Please try again."}, status_code=503
    )


@app.get("/_ready", include_in_schema=False)
async def ready():
    """Private startup handshake; the public health check also probes PostgreSQL."""
    return {"ready": True, "backend": "fastapi"}


@router.get("/health", tags=["Service"], response_model=Health, responses={503: {"model": Health}})
async def health(request: Request):
    try:
        await request.app.state.repository.call("health")
        return Health(ok=True, database="connected")
    except StorageUnavailable:
        return JSONResponse(Health(ok=False, database="unavailable").wire(), status_code=503)


@router.get("/recommendations", tags=["Service"], response_model=Capabilities)
async def capabilities(request: Request):
    return Capabilities(ai_available=bool(request.app.state.intelligence.key))


@router.get("/destinations", tags=["Discovery"], response_model=list[Destination])
async def catalog(
    q: Annotated[str, Query(max_length=160)] = "", tag: Annotated[str, Query(max_length=80)] = ""
):
    return [
        d
        for d in DESTINATIONS
        if q.casefold() in f"{d.name} {d.region} India".casefold()
        and (not tag or tag.casefold() in {s.casefold() for s in d.tags})
    ]


@router.get("/destinations/{destination_id}", tags=["Discovery"], response_model=Destination)
async def destination(destination_id: str):
    return get_place(destination_id)


def get_place(destination_id: str) -> Destination:
    if destination_id not in BY_ID:
        raise HTTPException(404, "This destination is not in our current travel guide.")
    return BY_ID[destination_id]


@router.post("/recommendations", tags=["Discovery"], response_model=Recommendations)
async def find_matches(preferences: Preferences, request: Request, session: Session):
    return await request.app.state.intelligence.recommendations(preferences)


@router.post("/chat", tags=["Travel companion"], response_model=ChatReply)
async def travel_chat(body: ChatRequest, request: Request, session: Session):
    return await request.app.state.intelligence.chat(body)


@router.get("/saved", tags=["My collection"], response_model=SavedList)
async def saved_places(request: Request, session: Session):
    return SavedList(ids=await request.app.state.repository.call("places.list", session))


@router.post("/saved", tags=["My collection"], response_model=SavedState)
async def save_place(body: PlaceRequest, request: Request, session: Session):
    get_place(body.destination_id)
    await request.app.state.repository.call("places.add", session, destinationId=body.destination_id)
    return SavedState(saved=True)


@router.delete("/saved", tags=["My collection"], response_model=SavedState)
async def remove_place(body: PlaceRequest, request: Request, session: Session):
    await request.app.state.repository.call("places.remove", session, destinationId=body.destination_id)
    return SavedState(saved=False)


@router.get("/trips", tags=["My collection"], response_model=TripList)
async def list_trips(request: Request, session: Session):
    return {"trips": await request.app.state.repository.call("trips.list", session)}


@router.post("/trips", tags=["My collection"], response_model=TripResponse, status_code=201)
async def create_trip(body: CreateTrip, request: Request, session: Session):
    d = get_place(body.destination_id)
    p = body.preferences
    plan = await request.app.state.intelligence.itinerary(d, p)
    trip = await request.app.state.repository.call(
        "trips.create",
        session,
        id=str(uuid4()),
        destinationId=d.id,
        title=f"{p.days} slow days in {d.name}",
        preferences=p.wire(),
        itinerary=plan.wire(),
    )
    return {"trip": trip}


@router.patch("/trips", tags=["My collection"], response_model=TripResponse)
async def update_trip(
    body: Annotated[StyleUpdate | ActivityUpdate, Body(discriminator="action")],
    request: Request,
    session: Session,
):
    repository = request.app.state.repository
    row = await repository.call("trips.get", session, id=str(body.id))
    if not row:
        raise HTTPException(404, "This trip was not found.")
    revision = row.pop("revision")
    trip = Trip.model_validate(row)
    if isinstance(body, StyleUpdate):
        trip.preferences.style = body.style
        trip.itinerary = await request.app.state.intelligence.itinerary(
            get_place(trip.destination_id), trip.preferences
        )
    else:
        activity = next(
            (a for day in trip.itinerary.days for a in day.activities if a.id == body.activity_id), None
        )
        if not activity:
            raise HTTPException(404, "This activity was not found.")
        activity.description = body.description
    changed = await repository.call(
        "trips.update",
        session,
        id=str(body.id),
        revision=revision,
        preferences=trip.preferences.wire(),
        itinerary=trip.itinerary.wire(),
    )
    if not changed:
        raise HTTPException(409, "This trip changed in another tab. Reopen it before saving your edit.")
    return {"trip": changed}


@router.delete("/trips", tags=["My collection"], response_model=Deleted)
async def delete_trip(body: TripId, request: Request, session: Session):
    if not await request.app.state.repository.call("trips.remove", session, id=str(body.id)):
        raise HTTPException(404, "This trip was not found.")
    return Deleted(deleted=True)


app.include_router(router)
