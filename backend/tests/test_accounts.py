"""Pruebas de cuentas, sesión y perfil con un Google simulado. Ejecutar: ./.venv/bin/python tests/test_accounts.py"""
import os, sys, tempfile, warnings
from urllib.parse import quote
warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
tmp = tempfile.mkdtemp()
os.environ.update(AJEDRANK_DATA=tmp, AJEDRANK_DEV_LOGIN="1", GOOGLE_CLIENT_ID="fake-id", GOOGLE_CLIENT_SECRET="fake-secret")
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from fastapi.testclient import TestClient
from app import main

GOOGLE = {}  # lo que «Google» responderá en el callback


async def fake_redirect(request, redirect_uri):
    return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?redirect_uri=" + redirect_uri)


async def fake_token(request):
    return {"userinfo": dict(GOOGLE)}

main.oauth.google.authorize_redirect = fake_redirect
main.oauth.google.authorize_access_token = fake_token

LOCAL = dict(base_url="http://localhost")
REMOTE = dict(base_url="https://ajedrank.example.com", headers={"x-forwarded-for": "203.0.113.5"})


def sign_in(client, sub, email, name, verified=True, nxt="/"):
    GOOGLE.clear(); GOOGLE.update(sub=sub, email=email, email_verified=verified, name=name, picture="https://img/x.png")
    client.get("/auth/google/login?next=" + quote(nxt, safe="/"), follow_redirects=False)
    return client.get("/auth/google/callback?code=abc&state=zzz", follow_redirects=False)


with TestClient(main.app, **LOCAL) as owner, TestClient(main.app, **REMOTE) as ana, TestClient(main.app, **REMOTE) as beto, TestClient(main.app, **REMOTE) as anon:
    # --- sin sesión
    assert anon.get("/api/me").json() == {"user": None, "auth": {"google": True, "dev": True}}
    assert anon.get("/api/me/profile").status_code == 401 and anon.patch("/api/me", json={"bio": "x"}).status_code == 401
    r = anon.get("/auth/google/login?next=/x", follow_redirects=False)
    assert r.status_code in (302, 307) and "accounts.google.com" in r.headers["location"]

    # --- registro con Google: crea cuenta + jugador; el primero es administrador
    r = sign_in(ana, "g-111", "ana@gmail.com", "Ana López", nxt="/#/perfil")
    assert r.status_code == 303 and r.headers["location"] == "/#/perfil", r.headers
    me = ana.get("/api/me").json()["user"]
    assert me["username"] == "Ana López" and me["email"] == "ana@gmail.com" and me["is_admin"] and me["player_id"], me
    assert main.player_store.get(me["player_id"])["name"] == "Ana López"
    assert sign_in(beto, "g-222", "beto@gmail.com", "Ana López").status_code == 303
    b = beto.get("/api/me").json()["user"]
    assert b["username"] == "Ana López 2" and not b["is_admin"], b           # nombre repetido -> se desambigua
    assert sign_in(ana, "g-111", "ana@gmail.com", "Otro nombre").status_code == 303
    assert ana.get("/api/me").json()["user"]["id"] == me["id"] 
    with main.users.db.engine.connect() as c:
        assert c.execute(text("select count(*) from users")).scalar() == 2, "volver a entrar no duplica la cuenta"

    # --- seguridad del inicio de sesión
    assert sign_in(TestClient(main.app, **REMOTE), "g-333", "x@gmail.com", "X", verified=False).status_code == 400
    assert sign_in(anon, "g-444", "c@gmail.com", "Cata", nxt="//evil.com").headers["location"] == "/", "no debe redirigir fuera del sitio"
    anon.post("/auth/logout"); assert anon.get("/api/me").json()["user"] is None
    assert anon.post("/auth/dev", json={"email": "z@z.com"}).status_code == 404, "el acceso de desarrollo no existe desde fuera"
    # --- perfil
    assert ana.patch("/api/me", json={"username": "ab"}).status_code == 400
    assert ana.patch("/api/me", json={"username": "<script>"}).status_code == 400
    assert ana.patch("/api/me", json={"username": b["username"]}).status_code == 400, "nombre ya usado"
    assert ana.patch("/api/me", json={"country": "Chile"}).status_code == 400 and ana.patch("/api/me", json={"bio": "x" * 201}).status_code == 400
    r = ana.patch("/api/me", json={"username": "Anita", "bio": " Me gusta el gambito ", "country": "cl"}).json()["user"]
    assert (r["username"], r["bio"], r["country"]) == ("Anita", "Me gusta el gambito", "CL")
    assert main.player_store.get(me["player_id"])["aliases"] == ["Ana López"], "el nombre viejo sigue enlazando partidas antiguas"

    # --- lo que puede hacer alguien de fuera (con o sin sesión)
    for c in (anon, ana):
        assert c.get("/api/games").status_code == 403 and c.get("/api/players").status_code == 403 and c.delete("/api/games/x").status_code == 403
    assert ana.get("/api/me/profile").json()["player"]["name"] == "Anita"
    assert ana.post("/api/me/claim", json={"player_id": "p1"}).status_code == 400, "p1 es la propia cuenta de Ana"
    assert beto.post("/api/me/claim", json={"player_id": "p1"}).status_code == 403, "un usuario normal de fuera no puede"

    # --- partida online ranked entre dos cuentas (nadie puede hacerse pasar por otro)
    spoof = ana.post("/api/online/new", json={"mode": "online", "player_id": "p999"})
    assert spoof.status_code == 403
    n = ana.post("/api/online/new", json={"mode": "online", "name": "cualquier cosa", "color": "white", "ranked": True, "public": True}).json()
    st = n["state"]
    assert st["players"]["white"]["name"] == "Anita" and st["players"]["white"]["player_id"] == me["player_id"] and st["ranked"]
    assert anon.post(f"/api/online/{st['id']}/join", json={"name": "Invitado"}).status_code == 400, "ranked pide cuenta"
    j = beto.post(f"/api/online/{st['id']}/join", json={"name": "falso", "player_id": me["player_id"]})
    assert j.status_code == 403, "no puede aceptar como otra cuenta"
    j = beto.post(f"/api/online/{st['id']}/join", json={}).json()
    assert j["state"]["players"]["black"]["player_id"] == b["player_id"]
    for tok, uci in [(n["token"], "f2f3"), (j["token"], "e7e5"), (n["token"], "g2g4"), (j["token"], "d8h4")]:
        r = ana.post(f"/api/online/{st['id']}/move", json={"token": tok, "uci": uci}); assert r.status_code == 200, r.text
    prof = beto.get("/api/me/profile").json()
    assert prof["player"]["wins"] == 1 and prof["player"]["rating"] > 1200, prof["player"]
    assert ana.get("/api/me/profile").json()["player"]["losses"] == 1
    lob = beto.get("/api/online/lobby").json()
    assert lob["me"] == "p:" + b["player_id"]

    # --- el dueño (localhost) sigue funcionando sin iniciar sesión
    assert owner.get("/api/games").status_code == 200 and owner.get("/api/me").json()["user"] is None
    assert owner.post("/api/online/new", json={"mode": "local", "name": "A", "opponent_name": "B"}).status_code == 200

    # --- borrar la cuenta: se van los datos personales, la partida queda sin identificar
    assert beto.delete("/api/me").status_code == 200 and beto.get("/api/me").json()["user"] is None
    assert main.player_store.get(b["player_id"])["name"].startswith("Jugador eliminado")
    assert "beto@gmail.com" not in str(owner.get("/api/players").json()) and owner.get("/api/games").json()["games"][0]["result"] == "0-1"
    assert sign_in(beto, "g-222", "beto@gmail.com", "Beto").status_code == 303 and beto.get("/api/me").json()["user"]["username"] == "Beto", "puede volver a registrarse"
print("OK cuentas")
