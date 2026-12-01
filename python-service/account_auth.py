"""Opt-in account authentication. Opaque sessions; no browser-issued workspace."""

import hashlib
import hmac
import json
import re
import secrets
import threading
import unicodedata
from email.headerregistry import Address
from email.errors import HeaderParseError
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from auth_context import principal
from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from database import connect, shared_data_enabled
from contact_validation import validate_phone
import settings

COOKIE = "__Host-socialmei-session"
SESSION_SECONDS = 24 * 60 * 60
REMEMBERED_SESSION_SECONDS = 7 * SESSION_SECONDS
HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
HASH_LIMIT = threading.BoundedSemaphore(2)
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))
TECHNICAL = {"/api/v1/integracoes/whatsapp/menu"} | {
    "/api/v1/integracoes/" + name
    for name in ["resumo", "clientes", "produtos", "vendas", "financeiro"]
}
PUBLIC = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/recovery/request",
    "/api/v1/auth/recovery/confirm",
    "/api/v1/auth/verification/confirm",
    "/api/v1/auth/invitations/inspect",
    "/api/v1/auth/invitations/accept",
}
router = APIRouter(prefix="/api/v1", tags=["accounts"])


def enabled():
    return settings.authentication_mode() != "disabled"


def origin():
    value = settings.authentication_origin()
    try:
        parsed = urlsplit(value)
        _ = parsed.port  # Validate malformed ports before accepting the origin.
    except ValueError:
        raise HTTPException(503, "Autenticação não configurada.") from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(503, "Autenticação não configurada.")
    return value


def require_enabled():
    if not enabled() or not shared_data_enabled():
        raise HTTPException(503, "Autenticação não ativada neste ambiente.")
    if settings.authentication_mode() != "enabled":
        raise HTTPException(503, "Autenticação não configurada.")
    origin()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def csrf(token):
    return hmac.new(token.encode(), b"socialmei-csrf-v1", hashlib.sha256).hexdigest()


def normalize_email(value):
    value = value.strip().lower()
    if len(value) > 255 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("Informe um e-mail válido.")
    try:
        if Address(addr_spec=value).addr_spec != value:
            raise ValueError()
    except (ValueError, HeaderParseError, IndexError):
        raise ValueError("Informe um único e-mail válido.") from None
    return value


COMMON_PASSWORDS = frozenset(
    [
        "12345678",
        "123456789",
        "1234567890",
        "01234567",
        "87654321",
        "password",
        "password1",
        "password123",
        "qwertyui",
        "qwerty123",
        "senha123",
        "senha1234",
        "admin123",
        "admin1234",
        "iloveyou",
        "abc12345",
    ]
)


def validate_new_password(value):
    if not 8 <= len(value) <= 128:
        raise ValueError("Use uma senha de 8 a 128 caracteres.")
    if value.casefold() in COMMON_PASSWORDS or len(set(value)) == 1:
        raise ValueError(
            "Esta senha é muito comum. Escolha uma senha menos previsível."
        )
    return value


def hash_password(value):
    validate_new_password(value)
    if not HASH_LIMIT.acquire(timeout=2):
        raise HTTPException(503, "Aguarde e tente novamente.")
    try:
        return HASHER.hash(value)
    finally:
        HASH_LIMIT.release()


def verify_password(value, hashed):
    if not HASH_LIMIT.acquire(timeout=2):
        raise HTTPException(503, "Aguarde e tente novamente.")
    try:
        return HASHER.verify(hashed, value)
    except (VerificationError, InvalidHashError):
        return False
    finally:
        HASH_LIMIT.release()


IDENTITY = "u.id, u.nome, u.email, u.telefone, c.administrador_plataforma, m.role, w.id AS workspace_id, w.slug AS workspace_slug, w.nome AS nome_negocio, w.configuracao, a.user_id IS NOT NULL AS _email_required, (a.verified_at IS NOT NULL AND a.email=u.email) AS _email_verified"


def session_identity(token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{64}", token or ""):
        return None
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"SELECT {IDENTITY} FROM socialmei.auth_sessoes s JOIN socialmei.users u ON u.id=s.user_id JOIN socialmei.auth_credenciais c ON c.user_id=u.id LEFT JOIN socialmei.auth_email_activation a ON a.user_id=u.id JOIN socialmei.workspace_members m ON m.user_id=u.id AND m.workspace_id=s.workspace_id JOIN socialmei.workspaces w ON w.id=m.workspace_id WHERE s.token_hash=%s AND s.revogada_em IS NULL AND s.expira_em>NOW() AND c.ativo",
            (digest(token),),
        )
        return cur.fetchone()


def public_identity(user, token, activation=None):
    result = {
        "usuario": {
            key: user[key]
            for key in ["id", "nome", "email", "telefone", "administrador_plataforma"]
        },
        "negocio": {
            "id": user["workspace_id"],
            "slug": user["workspace_slug"],
            "nome": user["nome_negocio"],
            "configuracao": user["configuracao"],
        },
        "papel": user["role"],
        "csrf_token": csrf(token),
    }
    from identity_activation import enabled as activation_enabled
    if activation is None and (user.get('_email_required') or activation_enabled()):
        activation = {'required': bool(user.get('_email_required')), 'verified': bool(user.get('_email_verified'))}
    if activation is not None:
        result['email_verification'] = activation
    return result


def current():
    user = principal.get()
    if not user:
        raise HTTPException(401, "Entre na sua conta.")
    return user


def admin():
    user = current()
    if not user["administrador_plataforma"]:
        raise HTTPException(403, "Acesso reservado ao administrador do projeto.")
    return user


REPORT_ONLY = {
    ("GET", "/api/v1/reporting/customers"),
    ("GET", "/api/v1/reporting/finance"),
    ("GET", "/api/v1/reporting/products"),
    ("GET", "/api/v1/reporting/overview"),
    ("GET", "/api/v1/reporting/overview.csv"),
    ("GET", "/api/v1/reporting/sales"),
    ("GET", "/api/v1/reporting/appointments"),
    ("GET", "/api/v1/auth/workspaces"),
    ("POST", "/api/v1/auth/workspaces/switch"),
    ("POST", "/api/v1/auth/logout"),
}


class AccountMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if (
            not enabled()
            or not path.startswith("/api/v1/")
            or (request.method == "GET" and path in TECHNICAL)
        ):
            return await call_next(request)
        context_token = None
        try:
            require_enabled()
            if path.startswith('/api/v1/public/booking/') and request.method in {'GET', 'POST'}:
                # Visitor routes enforce their own verified-contact boundary, never a browser account.
                response = await call_next(request)
                response.headers['Cache-Control'] = 'no-store'
                response.headers['Referrer-Policy'] = 'no-referrer'
                return response
            if (
                path in {"/api/v1/auth/registration", "/api/v1/auth/session"}
                and request.method == "GET"
            ):
                response = await call_next(request)
                response.headers["Cache-Control"] = "no-store"
                return response
            if (
                request.method not in {"GET", "HEAD", "OPTIONS"}
                and request.headers.get("origin") != origin()
            ):
                raise HTTPException(403, "Origem não permitida.")
            if path in PUBLIC and request.method == "POST":
                if (
                    request.headers.get("content-type", "").split(";", 1)[0].lower()
                    != "application/json"
                    or request.headers.get("x-socialmei-client") != "browser"
                ):
                    raise HTTPException(403, "Solicitação de autenticação inválida.")
                response = await call_next(request)
                response.headers["Cache-Control"] = "no-store"
                return response
            token = request.cookies.get(COOKIE, "")
            user = await run_in_threadpool(session_identity, token)
            if not user:
                raise HTTPException(401, "Sessão ausente ou expirada. Entre novamente.")
            from identity_activation import guard
            await run_in_threadpool(guard, user, path)
            if user["role"] == "report_viewer" and (request.method, path) not in REPORT_ONLY:
                raise HTTPException(403, "Esta conta permite consultar somente relatórios.")
            expected_identity = request.headers.get("x-socialmei-identity")
            if (
                expected_identity is not None
                and expected_identity != f"{user['id']}:{user['workspace_id']}"
            ):
                raise HTTPException(
                    409, "A conta mudou em outra aba. Atualize antes de continuar."
                )
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                if not hmac.compare_digest(
                    request.headers.get("x-socialmei-csrf", "").encode(),
                    csrf(token).encode(),
                ):
                    raise HTTPException(403, "Confira a sessão antes de salvar.")
                if user["role"] in {"viewer", "report_viewer"} and not path.startswith("/api/v1/auth/"):
                    raise HTTPException(403, "Este acesso permite somente leitura.")
            if (
                path.startswith("/api/v1/transferencias")
                and not user["administrador_plataforma"]
            ):
                raise HTTPException(
                    403, "Transferência reservada ao administrador do projeto."
                )
            context_token = principal.set(user)
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        except HTTPException as error:
            return JSONResponse(
                {"detail": error.detail},
                status_code=error.status_code,
                headers={"Cache-Control": "no-store", **(error.headers or {})},
            )
        except psycopg.Error:
            return JSONResponse(
                {"detail": "Autenticação temporariamente indisponível."},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )
        finally:
            if context_token is not None:
                principal.reset(context_token)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Strict):
    email: str = Field(max_length=255)
    senha: str = Field(min_length=1, max_length=128)
    lembrar: bool = False

    _email = field_validator("email")(normalize_email)


class Register(Login):
    _phone = field_validator("telefone")(validate_phone)

    nome: str = Field(min_length=1, max_length=160)
    telefone: str = Field(default="", max_length=40)
    senha: str = Field(min_length=8, max_length=128)
    _password = field_validator("senha")(validate_new_password)
    convite: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{64}$")

    @field_validator("nome")
    @classmethod
    def name(cls, value):
        if not value.strip():
            raise ValueError("Informe seu nome.")
        return value.strip()


class Profile(Strict):
    _phone = field_validator("telefone")(validate_phone)

    nome: str | None = Field(default=None, min_length=1, max_length=160)
    telefone: str | None = Field(default=None, max_length=40)
    nome_negocio: str | None = Field(default=None, min_length=1, max_length=160)
    configuracao_negocio: dict | None = None

    @field_validator("configuracao_negocio")
    @classmethod
    def business_contact(cls, value):
        if value is not None and "telefone" in value:
            phone = value["telefone"]
            if phone is not None and not isinstance(phone, str):
                raise ValueError("Informe o telefone como texto.")
            validate_phone(phone)
        return value


class Password(Strict):
    atual: str = Field(min_length=1, max_length=128)
    nova: str = Field(min_length=8, max_length=128)
    _password = field_validator("nova")(validate_new_password)


class Invite(Strict):
    email: str = Field(max_length=255)
    _email = field_validator("email")(normalize_email)


class WorkspaceCreate(Strict):
    nome: str = Field(min_length=1, max_length=160, strict=True)
    segmento: str = Field(min_length=1, max_length=120, strict=True)
    idempotency_key: UUID

    @field_validator("nome", "segmento")
    @classmethod
    def clean_text(cls, value):
        value = unicodedata.normalize("NFC", " ".join(value.split()))
        if not value or any(unicodedata.category(char).startswith("C") for char in value):
            raise ValueError("Informe um texto válido.")
        return value


def login_peer_key(request):
    # Only use the ASGI peer. Forwarded headers are interpreted by the server's
    # trusted proxy configuration, never by this route.
    try:
        peer = ip_address(request.client.host if request.client else "")
    except ValueError:
        return None
    if getattr(peer, "ipv4_mapped", None):
        peer = peer.ipv4_mapped
    # A private peer can be the same reverse proxy for every account.
    if not peer.is_global or peer.is_multicast:
        return None
    if peer.version == 6:
        return str(ip_network((peer, 64), strict=False))
    return str(peer)


def throttle(address, action, *, timeout_seconds=None, login_peer=None):
    # Database counters survive process/container restart. No password or email in keys.
    if timeout_seconds is not None and (type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 10):
        raise ValueError("Limite de espera inválido.")
    buckets = []
    if action != "login":
        buckets.append(("global:" + action, 60, 30))
    elif login_peer:
        buckets.append(("login-peer:" + login_peer, 60, 30))
    buckets.append((action + ":" + address, 900, 10))
    with connect() as conn:
        if timeout_seconds is not None:
            conn.execute("SELECT set_config('lock_timeout',%s,true),set_config('statement_timeout',%s,true)",
                         (str(timeout_seconds) + 's', str(timeout_seconds) + 's'))
        for key, seconds, maximum in buckets:
            count = conn.execute(
                "INSERT INTO socialmei.auth_limites (chave) VALUES (%s) ON CONFLICT (chave) DO UPDATE SET tentativas=CASE WHEN auth_limites.inicio<NOW()-make_interval(secs=>%s) THEN 1 ELSE auth_limites.tentativas+1 END, inicio=CASE WHEN auth_limites.inicio<NOW()-make_interval(secs=>%s) THEN NOW() ELSE auth_limites.inicio END RETURNING tentativas",
                (digest(key), seconds, seconds),
            ).fetchone()[0]
            if count > maximum:
                conn.commit()
                raise HTTPException(
                    429,
                    "Aguarde antes de tentar novamente.",
                    headers={"Retry-After": str(seconds)},
                )


def issue_session(conn, user_id, workspace_id, response, remember, *, previous=None):
    token = secrets.token_urlsafe(48)
    if previous is None:
        seconds = REMEMBERED_SESSION_SECONDS if remember else SESSION_SECONDS
        conn.execute(
            "INSERT INTO socialmei.auth_sessoes (token_hash,user_id,workspace_id,expira_em) VALUES (%s,%s,%s,NOW()+make_interval(secs=>%s))",
            (digest(token), user_id, workspace_id, seconds),
        )
    else:
        seconds = int(previous["remaining_seconds"])
        if seconds <= 0:
            raise HTTPException(401, "Sessão expirada. Entre novamente.")
        # Keep the original creation time so later rotations can infer the same cookie lifetime.
        conn.execute(
            "INSERT INTO socialmei.auth_sessoes "
            "(token_hash,user_id,workspace_id,criada_em,expira_em) VALUES (%s,%s,%s,%s,%s)",
            (digest(token), user_id, workspace_id, previous["criada_em"], previous["expira_em"]),
        )
    response.set_cookie(
        COOKIE,
        token,
        max_age=seconds if remember else None,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return token


def identity_in(conn, user_id, workspace_id):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"SELECT {IDENTITY} FROM socialmei.users u JOIN socialmei.auth_credenciais c ON c.user_id=u.id LEFT JOIN socialmei.auth_email_activation a ON a.user_id=u.id JOIN socialmei.workspace_members m ON m.user_id=u.id JOIN socialmei.workspaces w ON w.id=m.workspace_id WHERE u.id=%s AND w.id=%s AND c.ativo",
            (user_id, workspace_id),
        )
        return cur.fetchone()


@router.post("/auth/login")
def login(payload: Login, request: Request, response: Response):
    require_enabled()
    throttle(payload.email, "login", login_peer=login_peer_key(request))
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT u.id, c.senha_hash, c.ativo FROM socialmei.users u JOIN socialmei.auth_credenciais c ON c.user_id=u.id WHERE LOWER(BTRIM(u.email))=%s FOR UPDATE OF c",
            (payload.email,),
        )
        user = cur.fetchone()
        valid = verify_password(
            payload.senha, user["senha_hash"] if user else DUMMY_HASH
        )
        if not user or not user["ativo"] or not valid:
            raise HTTPException(400, "E-mail ou senha inválidos.")
        cur.execute(
            "WITH recent_workspace AS ("
            "SELECT s.workspace_id FROM socialmei.auth_sessoes s "
            "JOIN socialmei.workspace_members authorized USING (workspace_id,user_id) "
            "WHERE s.user_id=%s "
            "ORDER BY s.criada_em DESC,s.revogada_em DESC NULLS FIRST LIMIT 1"
            ") SELECT m.workspace_id FROM socialmei.workspace_members m "
            "LEFT JOIN recent_workspace r ON r.workspace_id=m.workspace_id "
            "WHERE m.user_id=%s ORDER BY (r.workspace_id IS NOT NULL) DESC,m.criado_em,m.workspace_id LIMIT 1",
            (user["id"], user["id"]),
        )
        membership = cur.fetchone()
        if not membership:
            raise HTTPException(400, "E-mail ou senha inválidos.")
        token = issue_session(
            conn, user["id"], membership["workspace_id"], response, payload.lembrar
        )
        conn.execute(
            "INSERT INTO socialmei.auth_auditoria (user_id,acao) VALUES (%s,'login')",
            (user["id"],),
        )
        result = public_identity(
            identity_in(conn, user["id"], membership["workspace_id"]), token
        )
    return result


@router.get("/auth/registration")
def registration_policy():
    require_enabled()
    result = {"mode": settings.registration_mode()}
    from identity_activation import enabled as activation_enabled
    if activation_enabled():
        result['email_verification_required'] = True
    return result


@router.post("/auth/register", status_code=201)
def register(payload: Register, response: Response):
    require_enabled()
    import identity_activation
    if identity_activation.enabled():
        identity_activation.configured()
    throttle(payload.email, "register")
    use_invite = settings.registration_mode() != "open" or payload.convite is not None
    if use_invite and not payload.convite:
        raise HTTPException(400, "Informe o convite recebido do administrador.")
    try:
        with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            if use_invite:
                cur.execute(
                    "SELECT token_hash FROM socialmei.auth_convites WHERE token_hash=%s AND email=%s AND usado_em IS NULL AND revogado_em IS NULL AND expira_em>NOW() FOR UPDATE",
                    (digest(payload.convite), payload.email),
                )
                if not cur.fetchone():
                    raise HTTPException(
                        400, "Cadastro não concluído. Confira seu convite e os dados."
                    )
            hashed = hash_password(payload.senha)
            user_id = conn.execute(
                "INSERT INTO socialmei.users (email,nome,telefone) VALUES (%s,%s,%s) RETURNING id",
                (payload.email, payload.nome, payload.telefone),
            ).fetchone()[0]
            workspace_id = conn.execute(
                "INSERT INTO socialmei.workspaces (slug,nome) VALUES (%s,%s) RETURNING id",
                ("mei-" + uuid4().hex, ("Negócio de " + payload.nome)[:160]),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO socialmei.auth_credenciais (user_id,senha_hash) VALUES (%s,%s)",
                (user_id, hashed),
            )
            conn.execute(
                "INSERT INTO socialmei.workspace_members (workspace_id,user_id,role) VALUES (%s,%s,'owner')",
                (workspace_id, user_id),
            )
            if use_invite:
                conn.execute(
                    "UPDATE socialmei.auth_convites SET usado_em=NOW(),user_id=%s WHERE token_hash=%s",
                    (user_id, digest(payload.convite)),
                )
            conn.execute(
                "INSERT INTO socialmei.auth_auditoria (user_id,acao) VALUES (%s,'cadastro')",
                (user_id,),
            )
            identity_activation.enroll(conn, user_id, payload.email)
            token = issue_session(
                conn, user_id, workspace_id, response, payload.lembrar
            )
            activation = {'required': True, 'verified': False} if identity_activation.enabled() else None
            return public_identity(identity_in(conn, user_id, workspace_id), token, activation)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            400,
            "Cadastro não concluído. Caso já tenha uma conta, tente entrar ou redefinir a senha.",
        ) from None


@router.get("/auth/me")
def me(request: Request):
    require_enabled()
    return public_identity(current(), request.cookies[COOKIE])


@router.get("/auth/session")
def browser_session(request: Request):
    # Um 401 esperado aqui invalida o Basic já informado no navegador.
    require_enabled()
    token = request.cookies.get(COOKIE, "")
    user = session_identity(token)
    return public_identity(user, token) if user else None


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    require_enabled()
    with connect() as conn:
        conn.execute(
            "UPDATE socialmei.auth_sessoes SET revogada_em=NOW() WHERE token_hash=%s",
            (digest(request.cookies[COOKIE]),),
        )
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")


@router.post("/auth/password", status_code=204)
def password(payload: Password, response: Response):
    user = current()
    throttle(user["email"], "password")
    with connect() as conn:
        row = conn.execute(
            "SELECT senha_hash FROM socialmei.auth_credenciais WHERE user_id=%s AND ativo FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(payload.atual, row[0]):
            raise HTTPException(400, "Confira sua senha atual.")
        conn.execute(
            "UPDATE socialmei.auth_credenciais SET senha_hash=%s,senha_alterada_em=NOW() WHERE user_id=%s",
            (hash_password(payload.nova), user["id"]),
        )
        conn.execute(
            "UPDATE socialmei.auth_sessoes SET revogada_em=NOW() WHERE user_id=%s AND revogada_em IS NULL",
            (user["id"],),
        )
        conn.execute(
            "INSERT INTO socialmei.auth_auditoria (user_id,acao) VALUES (%s,'senha_alterada')",
            (user["id"],),
        )
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")


@router.patch("/auth/profile")
def profile(payload: Profile, request: Request):
    user = current()
    if (
        payload.nome_negocio is not None or payload.configuracao_negocio is not None
    ) and user["role"] not in {"owner", "admin"}:
        raise HTTPException(403, "Somente o responsável pode alterar o negócio.")
    import json

    business = payload.configuracao_negocio
    if business is not None:
        allowed = {"cnpj", "telefone", "horario", "pix", "logo"}
        if (
            set(business) - allowed
            or any(not isinstance(v, str) for v in business.values())
            or len(json.dumps(business).encode()) > 1500000
        ):
            raise HTTPException(422, "Confira os campos do negócio.")
        for key, value in business.items():
            if key != "logo" and len(value) > 160:
                raise HTTPException(422, "Confira os limites do negócio.")
            if (
                key == "logo"
                and value
                and not re.fullmatch(
                    r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+", value
                )
            ):
                raise HTTPException(422, "Logo inválida.")
    if any(
        v is not None and not v.strip() for v in [payload.nome, payload.nome_negocio]
    ):
        raise HTTPException(422, "Informe um nome.")
    with connect() as conn:
        if payload.nome is not None:
            conn.execute(
                "UPDATE socialmei.users SET nome=%s WHERE id=%s",
                (payload.nome.strip(), user["id"]),
            )
        if payload.telefone is not None:
            conn.execute(
                "UPDATE socialmei.users SET telefone=%s WHERE id=%s",
                (payload.telefone, user["id"]),
            )
        if payload.nome_negocio is not None:
            conn.execute(
                "UPDATE socialmei.workspaces SET nome=%s,atualizado_em=NOW() WHERE id=%s",
                (payload.nome_negocio.strip(), user["workspace_id"]),
            )
        if business is not None:
            conn.execute(
                "UPDATE socialmei.workspaces SET configuracao=configuracao || %s::jsonb,atualizado_em=NOW() WHERE id=%s",
                (json.dumps(business), user["workspace_id"]),
            )
        return public_identity(
            identity_in(conn, user["id"], user["workspace_id"]), request.cookies[COOKIE]
        )


@router.post("/auth/workspaces", status_code=201)
def create_workspace(payload: WorkspaceCreate, request: Request, response: Response):
    require_enabled()
    user = current()
    if request.headers.get("x-socialmei-identity") != f"{user['id']}:{user['workspace_id']}":
        raise HTTPException(409, "Atualize a conta antes de criar um negócio.")
    if user["role"] not in {"owner", "admin"}:
        raise HTTPException(403, "Somente responsáveis podem adicionar negócios.")
    slug = "business-" + digest(f"{user['id']}:{payload.idempotency_key}")[:40]
    fingerprint = digest(json.dumps(
        [payload.nome, payload.segmento], ensure_ascii=False, separators=(",", ":")
    ))
    with connect() as conn:
        conn.row_factory = dict_row
        # Serialize creation for this identity, including different retry keys.
        conn.execute("SET LOCAL lock_timeout='5s'")
        credential = conn.execute(
            "SELECT user_id FROM socialmei.auth_credenciais WHERE user_id=%s AND ativo FOR UPDATE",
            (user["id"],),
        ).fetchone()
        active = conn.execute(
            "SELECT m.role FROM socialmei.auth_sessoes s JOIN socialmei.workspace_members m "
            "ON m.user_id=s.user_id AND m.workspace_id=s.workspace_id "
            "WHERE s.token_hash=%s AND s.user_id=%s AND s.workspace_id=%s "
            "AND s.revogada_em IS NULL AND s.expira_em>NOW() FOR SHARE OF s,m",
            (digest(request.cookies.get(COOKIE, "")), user["id"], user["workspace_id"]),
        ).fetchone()
        if not credential or not active:
            raise HTTPException(401, "Sessão expirada. Entre novamente.")
        if active["role"] not in {"owner", "admin"}:
            raise HTTPException(403, "Somente responsáveis podem adicionar negócios.")
        existing = conn.execute(
            "SELECT w.id,w.slug,w.nome,w.configuracao FROM socialmei.workspaces w "
            "JOIN socialmei.workspace_members m ON m.workspace_id=w.id "
            "WHERE w.slug=%s AND m.user_id=%s AND m.role='owner'",
            (slug, user["id"]),
        ).fetchone()
        if existing:
            if existing["configuracao"].get("creation_fingerprint") != fingerprint:
                raise HTTPException(409, "Esta tentativa já foi usada com outros dados.")
            response.status_code = 200
            return {"negocio": existing, "papel": "owner", "created": False}
        owned = conn.execute(
            "SELECT w.nome FROM socialmei.workspaces w JOIN socialmei.workspace_members m "
            "ON m.workspace_id=w.id WHERE m.user_id=%s AND m.role='owner'",
            (user["id"],),
        ).fetchall()
        if any(unicodedata.normalize("NFC", " ".join(row["nome"].split())).casefold()
               == payload.nome.casefold() for row in owned):
            raise HTTPException(409, "Você já possui um negócio com esse nome. Confira Meus negócios.")
        if len(owned) >= 20:
            raise HTTPException(429, "Limite de 20 negócios por responsável atingido.")
        throttle(str(user["id"]), "create_workspace")
        created = conn.execute(
            "INSERT INTO socialmei.workspaces(slug,nome,configuracao) VALUES(%s,%s,%s::jsonb) "
            "RETURNING id,slug,nome,configuracao",
            (slug, payload.nome, json.dumps({
                "segmento": payload.segmento, "creation_fingerprint": fingerprint
            })),
        ).fetchone()
        conn.execute(
            "INSERT INTO socialmei.workspace_members(workspace_id,user_id,role) VALUES(%s,%s,'owner')",
            (created["id"], user["id"]),
        )
        conn.execute(
            "INSERT INTO socialmei.auth_auditoria(user_id,acao) VALUES(%s,'negocio_criado')",
            (user["id"],),
        )
        return {"negocio": created, "papel": "owner", "created": True}


def create_invite(conn, address, actor):
    address = normalize_email(address)
    row = conn.execute(
        "SELECT 1 FROM socialmei.auth_credenciais WHERE user_id=%s AND ativo AND administrador_plataforma FOR UPDATE",
        (actor,),
    ).fetchone()
    if not row:
        raise HTTPException(403, "Administrador indisponível.")
    if conn.execute(
        "SELECT 1 FROM socialmei.users WHERE LOWER(BTRIM(email))=%s", (address,)
    ).fetchone():
        raise HTTPException(409, "E-mail já cadastrado. Use recuperação de acesso.")
    conn.execute(
        "UPDATE socialmei.auth_convites SET revogado_em=NOW() WHERE email=%s AND usado_em IS NULL AND revogado_em IS NULL",
        (address,),
    )
    token = secrets.token_urlsafe(48)
    conn.execute(
        "INSERT INTO socialmei.auth_convites (token_hash,email,criado_por,expira_em) VALUES (%s,%s,%s,NOW()+INTERVAL '3 days')",
        (digest(token), address, actor),
    )
    conn.execute(
        "INSERT INTO socialmei.auth_auditoria (user_id,acao) VALUES (%s,'convite_criado')",
        (actor,),
    )
    return token


@router.get("/admin/users")
def users():
    admin()
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT u.id,u.nome,u.email,c.ativo,c.administrador_plataforma,u.criado_em FROM socialmei.users u JOIN socialmei.auth_credenciais c ON c.user_id=u.id ORDER BY u.id LIMIT 500"
        )
        return cur.fetchall()


@router.post("/admin/invites", status_code=201)
def invite(payload: Invite):
    actor = admin()
    with connect() as conn:
        return {
            "email": payload.email,
            "convite": create_invite(conn, payload.email, actor["id"]),
            "validade_dias": 3,
        }


@router.post("/admin/users/{user_id}/disable", status_code=204)
def disable(user_id: int):
    actor = admin()
    with connect() as conn:
        # All admin changes serialize to prevent last-admin races.
        conn.execute("SELECT pg_advisory_xact_lock(72426002)")
        row = conn.execute(
            "SELECT administrador_plataforma FROM socialmei.auth_credenciais WHERE user_id=%s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Conta não encontrada.")
        if row[0]:
            raise HTTPException(
                409, "Administradores são gerenciados pelo procedimento privado."
            )
        conn.execute(
            "UPDATE socialmei.auth_credenciais SET ativo=false WHERE user_id=%s",
            (user_id,),
        )
        conn.execute(
            "UPDATE socialmei.auth_sessoes SET revogada_em=NOW() WHERE user_id=%s AND revogada_em IS NULL",
            (user_id,),
        )
        conn.execute(
            "INSERT INTO socialmei.auth_auditoria (user_id,alvo_user_id,acao) VALUES (%s,%s,'conta_desativada')",
            (actor["id"], user_id),
        )
