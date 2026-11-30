"""Synthetic HTTP driver injected into the isolated rollback rehearsal."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
from http.cookies import SimpleCookie
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from zoneinfo import ZoneInfo


def call(path, method="GET", data=None, identity=None, signing_key=None):
    headers = {"Origin": "https://rollback.example.test", "X-SocialMEI-Client": "browser",
               "Content-Type": "application/json"}
    if identity:
        headers.update(Cookie=identity[0])
        headers["X-SocialMEI-CSRF"] = identity[1]
    body = None if data is None else json.dumps(data).encode()
    if signing_key:
        headers["X-Webhook-Hmac"] = hmac.new(signing_key.encode(), body, hashlib.sha512).hexdigest()
        headers["X-Webhook-Hmac-Algorithm"] = "sha512"
    req = Request("http://gateway" + path, headers=headers, method=method, data=body)
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        return response.status, body, response.headers


def account(name, action):
    data = {"email": name + "@example.test", "senha": "Strong-synthetic-9!"}
    if action == "register":
        data["nome"] = "Synthetic " + name
    status, body, headers = call("/api/v1/auth/" + action, "POST", data)
    assert status == (201 if action == "register" else 200), (action, status)
    cookies = SimpleCookie(headers["Set-Cookie"])
    cookie = "__Host-socialmei-session"
    return (cookie + "=" + cookies[cookie].value, body["csrf_token"]), body["negocio"]["id"]


def request(identity, path, method="GET", data=None, expected=200):
    code, body, _ = call("/api/v1" + path, method, data, identity)
    assert code == expected, (path, method, code, body.get("detail") if isinstance(body, dict) else None)
    return body


def seed():
    ids = {}
    for workspace in ("services", "commerce"):
        identity, ids[workspace] = account(workspace, "register")
        request(identity, "/clientes", "POST", {"nome": "Client " + workspace}, 201)
    print(json.dumps(ids))


def start_conversation(name, sender, recipient, subject, identity, other):
    now = int(datetime.now(timezone.utc).timestamp())
    event = {
        "id": "fixture-" + name, "timestamp": now * 1000, "event": "message",
        "session": "default", "engine": "WEBJS", "me": {"id": recipient},
        "payload": {"id": "false_" + sender + "_" + uuid4().hex, "timestamp": now, "from": sender,
                    "to": recipient, "fromMe": False, "hasMedia": False, "body": subject},
    }
    path = "/internal/waha/" + name + "/webhook"
    for field in ("processed", "duplicates"):
        status, replay, _ = call(path, "POST", event, signing_key=f"{sys.argv[2]}-{name}")
        assert status == 200 and replay[field] == 1, ("ingress", status, field, replay)
    conversation, = request(identity, "/message-enrichment/conversations")["items"]
    source, = conversation["messages"]
    assert source["text"] == subject
    customer, = request(identity, "/clientes")
    path = "/message-enrichment/conversations/" + str(conversation["id"]) + "/customer"
    request(other, path, expected=404)
    revision = request(identity, path)["revision"]
    linked = request(identity, path, "PATCH", {"expected_revision": revision, "cliente_id": customer["id"]})
    assert linked["customer"]["id"] == customer["id"]
    return customer, {"origin": "waha", "conversation_id": conversation["id"], "source_message_id": source["id"]}


def create_receivable(identity, sale, today):
    payload = {"operation_id": str(uuid4()), "expected_version": sale["versao"], "vencimento": today}
    path = "/financeiro/de-venda/" + str(sale["id"])
    entry = request(identity, path, "POST", payload, 201)
    assert request(identity, path, "POST", payload, 201)["id"] == entry["id"]
    assert entry["venda_id"] == sale["id"] and entry["cliente_id"] == sale["cliente_id"]
    return "/financeiro/" + str(entry["id"]), entry


def settle(identity, path, entry, amount, today):
    payload = {"operation_id": str(uuid4()), "expected_version": entry["versao"], "valor": amount, "data": today}
    next_entry = request(identity, path + "/liquidacoes", "POST", payload)
    assert request(identity, path + "/liquidacoes", "POST", payload) == next_entry
    return next_entry, payload["operation_id"]


def services_journey(identity, other, today):
    person, context = start_conversation("services", "222@c.us", "111@c.us", "Synthetic booking", identity, other)
    service = request(identity, "/produtos", "POST",
                      {"nome": "Synthetic service", "preco": "80.00", "tipo": "Servi\u00e7o", "duracao_minutos": 30}, 201)
    calendar = "/agenda/channel-booking"
    resource = request(identity, "/agenda/resources", "POST", {"operation_id": str(uuid4()), "nome": "Synthetic staff"}, 201)
    request(identity, calendar, "PUT", {"expected_revision": 0, "policy": {
        "enabled": True, "timezone": "UTC", "lead_minutes": 0,
        "hours": [{"weekday": weekday, "opens": "09:00", "closes": "17:00"} for weekday in range(7)],
    }})
    visible, = request(identity, calendar + "/services", "POST", context)["items"]
    assert visible["id"] == service["id"]
    request(other, calendar + "/services", "POST", context, 404)
    day = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    slot = request(identity, calendar + "/slots", "POST", {
        **context, "service_id": service["id"], "resource_id": resource["id"], "day": day,
    })["items"][0]
    confirmation = {**context, "confirmation": slot["confirmation"], "confirmed": True}
    appointment = request(identity, calendar + "/confirm", "POST", confirmation)
    assert appointment["cliente_id"] == person["id"]
    assert request(identity, calendar + "/confirm", "POST", confirmation)["id"] == appointment["id"]
    booking_path = "/agenda/appointments/" + appointment["id"]
    presence = {"operation_id": str(uuid4()), "expected_revision": appointment["revision"], "status": "confirmed"}
    assert request(identity, booking_path + "/attendance", "POST", presence)["attendance"] == "confirmed"
    assert request(identity, booking_path + "/attendance", "POST", presence)["revision"] == 2
    assert len(request(identity, booking_path + "/history")["items"]) == 2
    request(other, booking_path + "/history", expected=404)
    preference_path = booking_path + "/reminder-preference"
    preference = {"appointment_revision": 2, "expected_revision": 0,
                  "enabled": True, "lead_minutes": 60, "consent": True}
    saved = request(identity, preference_path, "PUT", preference)
    assert saved["enabled"] and saved["revision"] == 1
    assert request(identity, preference_path, "PUT", preference) == saved
    request(other, preference_path, expected=404)
    # Staff creates the sale for the customer and service confirmed above.
    sale = request(identity, "/vendas", "POST", {"operation_id": str(uuid4()), "produto_id": service["id"],
        "cliente_id": person["id"], "quantidade": 1, "preco": "80.00", "data": today}, 201)
    path, entry = create_receivable(identity, sale, today)
    paid, _ = settle(identity, path, entry, "80.00", today)
    assert paid["status"] == "pago" and request(identity, "/vendas/" + str(sale["id"]))["status"] == "Pago"
    request(other, path + "/liquidacoes", expected=404)
    print("Services: signed conversation, explicit booking and attendance, staff sale and receipt, tenant isolation")


def commerce_journey(identity, other, today):
    person, _ = start_conversation("commerce", "444@c.us", "333@c.us", "Synthetic product enquiry", identity, other)
    product = request(identity, "/produtos", "POST", {"nome": "Synthetic product", "preco": "10.00", "estoque": 5}, 201)
    opportunity = request(identity, "/opportunities", "POST",
                          {"operation_id": str(uuid4()), "client_id": person["id"], "title": "Synthetic product enquiry"}, 201)
    conversion_path = "/opportunities/" + opportunity["id"] + "/convert"
    conversion = {"operation_id": str(uuid4()), "expected_revision": opportunity["revision"],
                  "sale": {"produto_id": product["id"], "quantidade": 3, "preco": "10.00", "data": today}}

    def convert(_):
        return request(identity, conversion_path, "POST", conversion, 201)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, replay = pool.map(convert, [0, 1])
    assert first["sale_id"] == replay["sale_id"] and first["outcome"] == "won"
    request(other, conversion_path, "POST", conversion, 404)
    sale_path = "/vendas/" + str(first["sale_id"])
    sale = request(identity, sale_path)
    assert sale["cliente_id"] == person["id"]
    assert request(identity, "/produtos/" + str(product["id"]))["estoque"] == 2
    stock_path = f"/produtos/{product['id']}/movimentacoes"
    movements = request(identity, stock_path)["items"]
    debit, = [entry for entry in movements if entry["sale_id"] == sale["id"]]
    assert (debit["previous_stock"], debit["current_stock"]) == (5, 2)
    request(other, stock_path, expected=404)
    path, entry = create_receivable(identity, sale, today)
    partial, first_payment = settle(identity, path, entry, "12.00", today)
    assert Decimal(partial["liquidado_parcial"]) == 12 and partial["status"] == "aberto"
    paid, _ = settle(identity, path, partial, "18.00", today)
    assert paid["status"] == "pago" and request(identity, sale_path)["status"] == "Pago"
    reversal = {"operation_id": str(uuid4()), "expected_version": paid["versao"],
                "parcela_id": first_payment, "motivo": "Synthetic receipt correction"}
    corrected = request(identity, path + "/estornar-parcela", "POST", reversal)
    assert request(identity, path + "/estornar-parcela", "POST", reversal) == corrected
    assert Decimal(corrected["liquidado_parcial"]) == 18 and corrected["status"] == "aberto"
    assert request(identity, sale_path)["status"] == "Pendente"
    request(other, path + "/liquidacoes", expected=404)
    print("Commerce: signed conversation, opportunity conversion replay, stock debit, linked receivable, partials, reversal and tenant isolation")


def check_recovery(services, commerce):
    today = datetime.now(timezone.utc).date()
    period = f"?from_date={today - timedelta(days=1)}&to_date={today + timedelta(days=2)}"
    appointment, = request(services, "/agenda/appointments" + period)["items"]
    assert appointment["attendance"] == "confirmed"
    assert request(services, f"/agenda/appointments/{appointment['id']}/reminder-preference")["enabled"]
    assert request(commerce, "/agenda/appointments" + period)["items"] == []
    opportunity, = request(commerce, "/opportunities")["items"]
    assert opportunity["outcome"] == "won" and opportunity["sale_status"] == "Pendente"
    receivable, = request(commerce, "/financeiro")
    assert receivable["venda_id"] == opportunity["sale_id"] and Decimal(receivable["liquidado_parcial"]) == 18
    product, = request(commerce, "/produtos")
    assert product["estoque"] == 2
    print("Recovered API read back the confirmed appointment and corrected receivable in their own workspaces")


if sys.argv[1] == "probe":
    assert call("/health/db")[0] == 200, "database readiness"
    assert call("/socialmei-app.html")[0] == 200, "frontend readiness"
    assert call("/config.js")[0] == 200, "readonly browser config mount"
    if sys.argv[2] == "candidate":
        assert b"Hor" in call("/scripts/agenda-hours.js")[1], "agenda asset"
    with urlopen("http://menu:8000/health", timeout=5) as response:
        assert response.status == 200
elif sys.argv[1] == "fenced":
    for path, method in (("/health/db", "GET"), ("/api/v1/vendas", "POST"),
                         ("/api/v1/financeiro/42/pagar", "POST"), ("/internal/test", "POST")):
        assert call(path, method, {})[0] == 503, "maintenance must fail closed"
elif sys.argv[1] == "seed":
    seed()
elif sys.argv[1] == "write":
    date = datetime.now(ZoneInfo("America/Recife")).date().isoformat()
    services, _ = account("services", "login")
    commerce, _ = account("commerce", "login")
    services_journey(services, commerce, date)
    commerce_journey(commerce, services, date)
elif sys.argv[1] == "check":
    services, _ = account("services", "login")
    commerce, _ = account("commerce", "login")
    check_recovery(services, commerce)
else:
    raise SystemExit("Unknown rehearsal mode")
