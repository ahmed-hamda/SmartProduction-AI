"""Transport HTTP des événements SmartProduction vers n8n."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)


class N8nDeliveryError(Exception):
    """Erreur contrôlée ne contenant ni jeton ni corps de réponse."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Ne jamais transmettre le jeton à une destination redirigée.
        return None


def send_event(webhook_url, token, payload):
    """Envoie un événement et vérifie son accusé de réception.

    Les nouvelles tentatives seront gérées par la file d'événements Odoo.
    Cette fonction ne modifie aucune donnée Odoo.
    """
    webhook_url = (webhook_url or "").strip()
    token = (token or "").strip()

    if not webhook_url or not token:
        raise N8nDeliveryError("URL ou jeton n8n non configuré.")

    try:
        address = urlsplit(webhook_url)
        local_http = (
            address.scheme == "http"
            and address.hostname in ("127.0.0.1", "localhost", "::1")
        )

        if not address.hostname or not (
            address.scheme == "https" or local_http
        ):
            raise ValueError()

        if address.username or address.password or address.fragment:
            raise ValueError()

        # Vérifie également la validité du port.
        address.port
    except ValueError:
        raise N8nDeliveryError(
            "URL invalide : utiliser HTTPS ou HTTP sur localhost."
        ) from None

    event_id = payload.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        raise N8nDeliveryError("Identifiant d'événement manquant.")

    try:
        body = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise N8nDeliveryError("Contenu JSON invalide.") from None

    request = Request(
        webhook_url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
            "X-SmartProduction-Token": token,
        },
    )

    # Accès direct adapté à notre installation locale Windows/Docker.
    opener = build_opener(ProxyHandler({}), _NoRedirect())

    try:
        with opener.open(request, timeout=15) as response:
            if not 200 <= response.status < 300:
                raise N8nDeliveryError(
                    "Réponse HTTP inattendue de n8n."
                )

            raw_response = response.read(65537)
            if len(raw_response) > 65536:
                raise N8nDeliveryError("Réponse n8n trop volumineuse.")

    except HTTPError as error:
        status = error.code
        error.close()
        raise N8nDeliveryError(
            f"Requête refusée par n8n : HTTP {status}."
        ) from None
    except (URLError, TimeoutError, OSError):
        raise N8nDeliveryError(
            "n8n inaccessible ou délai de connexion dépassé."
        ) from None

    try:
        acknowledgement = json.loads(raw_response.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise N8nDeliveryError(
            "n8n n'a pas retourné un accusé JSON valide."
        ) from None

    if (
        not isinstance(acknowledgement, dict)
        or acknowledgement.get("accepted") is not True
        or acknowledgement.get("event_id") != event_id
    ):
        raise N8nDeliveryError(
            "Accusé de réception absent ou identifiant incorrect."
        )

    return acknowledgement