"""API du tableau de bord, protégée par la variable d'environnement ADMIN_TOKEN."""
import hmac
import os
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app import indexation, registre, stats
from app.scraper import url_publique

_echecs = defaultdict(list)


def verifier_acces(request: Request):
    attendu = os.getenv("ADMIN_TOKEN", "")
    if len(attendu) < 12:
        raise HTTPException(503, "Administration désactivée : définissez ADMIN_TOKEN (12 caractères minimum)")
    ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[0]
    recent = [t for t in _echecs[ip] if time.time() - t < 60]
    _echecs[ip] = recent
    if len(recent) >= 5:
        raise HTTPException(429, "Trop d'essais, attendez une minute")
    recu = request.headers.get("authorization", "").removeprefix("Bearer ")
    if not hmac.compare_digest(recu.encode(), attendu.encode()):
        recent.append(time.time())
        raise HTTPException(401, "Mot de passe incorrect")


routeur = APIRouter(prefix="/api/admin", dependencies=[Depends(verifier_acces)])


class Chatbot(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=8, max_length=300)
    color: str = Field(default="", pattern=r"^(#[0-9a-fA-F]{6})?$")
    welcome: str = Field(default="", max_length=200)
    questions: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("name", "url", "welcome")
    @classmethod
    def nettoyer(cls, valeur):
        return valeur.strip()

    @field_validator("name")
    @classmethod
    def nom_non_vide(cls, valeur):
        if not valeur:
            raise ValueError("Nom obligatoire")
        return valeur

    @field_validator("questions")
    @classmethod
    def nettoyer_questions(cls, valeurs):
        return [q.strip()[:100] for q in valeurs if q.strip()]


class Activation(BaseModel):
    active: bool


def _exiger(site_id):
    site = registre.trouver(site_id)
    if site is None:
        raise HTTPException(404, "Chatbot inconnu")
    return site


def _verifier_url(url):
    if not url_publique(url):
        raise HTTPException(422, "Adresse refusée : utilisez une URL publique en http(s)")


def _vue(site):
    return {**site, "indexation": registre.lire_etat(site["site_id"])}


@routeur.get("/sites")
def lister():
    return [_vue(s) for s in registre.lister()]


@routeur.get("/statistiques")
def statistiques():
    return stats.resumer()


@routeur.post("/sites", status_code=201)
def creer(chatbot: Chatbot):
    _verifier_url(chatbot.url)
    site = registre.creer({**chatbot.model_dump(), "active": True})
    indexation.planifier(site["site_id"])
    return _vue(site)


@routeur.put("/sites/{site_id}")
def modifier(site_id: str, chatbot: Chatbot):
    ancien = _exiger(site_id)
    url_change = ancien["url"] != chatbot.url
    if url_change:
        _verifier_url(chatbot.url)
        if indexation.occupe(site_id):
            raise HTTPException(409, "Indexation en cours, réessayez ensuite")
    site = registre.modifier(site_id, chatbot.model_dump())
    if url_change:
        registre.vider(site_id)  # les anciennes connaissances ne valent plus
        indexation.planifier(site_id)
    return _vue(site)


@routeur.patch("/sites/{site_id}/activation")
def activer(site_id: str, choix: Activation):
    _exiger(site_id)
    return _vue(registre.modifier(site_id, {"active": choix.active}))


@routeur.post("/sites/{site_id}/reindexer", status_code=202)
def reindexer(site_id: str):
    site = _exiger(site_id)
    _verifier_url(site["url"])
    if not indexation.planifier(site_id):
        raise HTTPException(409, "Indexation déjà en cours")
    return _vue(site)


@routeur.delete("/sites/{site_id}", status_code=204)
def supprimer(site_id: str):
    _exiger(site_id)
    if indexation.occupe(site_id):
        raise HTTPException(409, "Indexation en cours, réessayez ensuite")
    registre.supprimer(site_id)
    stats.effacer(site_id)
