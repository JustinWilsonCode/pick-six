"""The pick-six API.

Run:  uvicorn api.main:app --reload    then open http://127.0.0.1:8000/docs
"""

import logging
import os
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from api.database import DatabaseStore
from api.schemas import Error, GameDetail, GameList, SeasonRecord, Status
from api.store import NotReady, Store
from ml.record import totals

app = FastAPI(
    title="pick-six API",
    version="0.1.0",
    description="NFL picks from the pick-six model, compared with the Vegas favorite.",
)
games = APIRouter(prefix="/api/v1", tags=["games"])
record = APIRouter(prefix="/api/v1", tags=["record"])


def get_store():
    """The database if DATABASE_URL is set, otherwise the files. Tests replace this."""
    url = os.environ.get("DATABASE_URL")
    return DatabaseStore(url) if url else Store()


StoreDependency = Annotated[Store, Depends(get_store)]
NOT_READY = {503: {"model": Error, "description": "The data files can't be read"}}
NOT_FOUND = {404: {"model": Error, "description": "Not found"}}


@app.exception_handler(NotReady)
def not_ready(request: Request, error: NotReady):
    # the response stays vague; the server log gets the actual cause
    logging.getLogger("uvicorn.error").error("not ready: %s", error.__cause__ or error)
    return JSONResponse(status_code=503, content={"detail": str(error)})


@app.get("/health", response_model=Status, tags=["service"])
def health():
    """The service is running."""
    return {"status": "ok"}


@app.get("/ready", response_model=Status, tags=["service"], responses=NOT_READY)
def ready(store: StoreDependency):
    """The service can answer requests: the picks and games files can be read."""
    store.games(store.seasons()[-1])
    return {"status": "ready"}


@games.get("/games", response_model=GameList, responses=NOT_FOUND | NOT_READY)
def list_games(store: StoreDependency, week: Annotated[int | None, Query(ge=1)] = None):
    """One week's picks in the latest season. Without `week`, the latest week."""
    season = store.seasons()[-1]
    saved = store.games(season)
    week = week or max(game.week for game in saved)
    chosen = [game for game in saved if game.week == week]
    if not chosen:
        raise HTTPException(404, f"no picks for {season} week {week}")
    return {"season": season, "week": week, "games": chosen}


@games.get("/games/{game_id}", response_model=GameDetail, responses=NOT_FOUND | NOT_READY)
def get_game(game_id: str, store: StoreDependency):
    """One game in detail. A game ID starts with its season."""
    season = game_id.split("_")[0]
    if season in [str(saved) for saved in store.seasons()]:
        for game in store.games(int(season)):
            if game.game_id == game_id:
                return game
    raise HTTPException(404, f"no pick for game {game_id}")


@record.get("/record", response_model=SeasonRecord, responses=NOT_READY)
def get_record(store: StoreDependency):
    """The latest season's record against the Vegas favorite, overall and by week."""
    season = store.seasons()[-1]
    table, _ = store.load(season)
    weeks = [{"week": int(week)} | totals(rows) for week, rows in table.groupby("week")]
    return {"season": season, "total": totals(table), "weeks": weeks}


app.include_router(games)
app.include_router(record)
