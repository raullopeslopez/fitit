"""Integración exclusiva del sandbox con el diario y la interfaz de Fitit."""
from datetime import datetime, time, timedelta
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import ForeignKey, String, select, text
from sqlalchemy.orm import Mapped, mapped_column

from app.auth import create_access_token
from app.config import settings
from app.db import SessionMaker, engine
from app.main import app as fitit_api
from app.models import Base, Food, LogEntry, User
from app.schemas import LoginIn, TokenOut
from demo_diary import MADRID, calories_for_user


class SandboxIdentity(Base):
    __tablename__ = "sandbox_identities"
    issuer: Mapped[str] = mapped_column(String, primary_key=True)
    subject: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)


class PostgresDiary:
    def __init__(self, issuer, subjects, first_day):
        if not settings.is_production or engine.url.database != "fitit_diary_sandbox":
            raise ValueError("Se requiere la base separada del sandbox y configuración segura")
        if len(subjects) < 2 or not all(subjects) or len(set(subjects)) != len(subjects):
            raise ValueError("Vínculos de prueba inválidos")
        self.issuer = issuer
        self.subjects = subjects
        self.first_day = first_day
        self.engine = engine

    async def seed(self):
        # El bloqueo y la transacción cubren también despliegues solapados.
        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(17522810)"))
            await conn.run_sync(Base.metadata.create_all)
            from sqlalchemy.ext.asyncio import AsyncSession
            async with AsyncSession(bind=conn) as session:
                for index, subject in enumerate(self.subjects, 1):
                    if await session.get(SandboxIdentity, (self.issuer, subject)):
                        continue
                    user = User(username=f"diario-{index}")
                    session.add(user)
                    await session.flush()
                    session.add(SandboxIdentity(issuer=self.issuer, subject=subject, user_id=user.id))
                    if index == 2:
                        for offset in (0, 1):
                            day = self.first_day + timedelta(days=offset)
                            for kcal in (250.0, None):
                                session.add(LogEntry(user_id=user.id, log_date=day,
                                    logged_at=datetime.combine(day, time(12), MADRID), grams=100,
                                    food_name_snapshot="Muestra de control", kcal=kcal))
                found = await session.scalar(select(Food.id).where(
                    Food.source == "sandbox", Food.source_ref == "diary-250"))
                if found is None:
                    session.add(Food(name="Alimento de prueba", name_folded="alimento de prueba",
                                     source="sandbox", source_ref="diary-250", kcal_100g=250))
                await session.flush()

    async def user_id(self, issuer, subject):
        async with SessionMaker() as session:
            identity = await session.get(SandboxIdentity, (issuer, subject))
            if identity is None:
                raise ValueError("Cuenta sin diario de prueba vinculado")
            return identity.user_id

    async def calories(self, issuer, subject, now):
        return await calories_for_user(engine, await self.user_id(issuer, subject), now)

    def web_api(self):
        portal = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        portal.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                              allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                              allow_headers=["Authorization", "Content-Type", "X-Client-Version"])

        @portal.post("/auth/login", response_model=TokenOut)
        async def sandbox_login(payload: LoginIn):
            # El cliente web usa el correo de prueba en el campo «Usuario».
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(self.issuer + "/sign-in/email",
                    headers={"Origin": "https://" + urlsplit(self.issuer).netloc},
                    json={"email": payload.username, "password": payload.password})
            if response.status_code >= 500:
                raise HTTPException(503, "Neon Auth no disponible")
            if not response.is_success:
                raise HTTPException(401, "Credenciales inválidas")
            result = response.json()
            if not result.get("token") or not result.get("user", {}).get("id"):
                raise HTTPException(401, "Falta la sesión de Neon")
            try:
                user_id = await self.user_id(self.issuer, result["user"]["id"])
            except ValueError:
                raise HTTPException(403, "Cuenta sin diario de prueba vinculado") from None
            return TokenOut(access_token=create_access_token(user_id))

        portal.mount("/", fitit_api)
        return portal
