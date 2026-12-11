from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.db import Base, engine, get_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Enterprise Operations Intelligence Platform",
    version=settings.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "healthy", "service": "ramp-api", "version": settings.version}


@app.get("/api/tickets")
def list_tickets(db: Session = Depends(get_db)):
    tickets = db.scalars(select(models.Ticket).order_by(models.Ticket.id.desc())).all()
    return [
        {"id": t.id, "subject": t.subject, "status": t.status, "customer_id": t.customer_id}
        for t in tickets
    ]
