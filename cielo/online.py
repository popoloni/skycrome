"""Adattatore facoltativo per Astrometry.net. Chiamare solo dopo il consenso."""

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request

from cielo.presentation import _nova_draw_map


def _nova_json(route, deadline, data=None):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Tempo di attesa per Astrometry.net terminato.")
    form = None
    if data is not None:
        form = urllib.parse.urlencode({"request-json": json.dumps(data)}).encode("ascii")
    request = urllib.request.Request("https://nova.astrometry.net/api/" + route,
                                     data=form, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=min(15.0, remaining)) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Risposta troppo grande.")
        packet = json.loads(raw.decode("utf-8"))
        if not isinstance(packet, dict):
            raise ValueError("Formato JSON inatteso.")
    except (OSError, ValueError) as exc:
        raise RuntimeError("Astrometry.net non raggiungibile o risposta illeggibile (%s)."
                           % type(exc).__name__) from exc
    if packet.get("status") == "error" or packet.get("error"):
        if route == "login":
            raise RuntimeError("Accesso ad Astrometry.net negato. Verificare la chiave API.")
        message = str(packet.get("errormessage") or packet.get("error") or "errore")[:160]
        raise RuntimeError("Astrometry.net: " + message)
    return packet


def _nova_job(submission_id, deadline, progress):
    progress("Astrometry.net: richiesta %d in coda..." % submission_id)
    while time.monotonic() < deadline:
        record = _nova_json("submissions/%d" % submission_id, deadline)
        if record.get("error_message"):
            raise RuntimeError("Astrometry.net non ha elaborato la lista di stelle.")
        for pair in record.get("job_calibrations", []):
            if len(pair) == 2 and pair[0] and pair[1]:
                return int(pair[0])
        statuses = []
        for job in record.get("jobs", []):
            if job:
                status = _nova_json("jobs/%d" % int(job), deadline).get("status")
                if status == "success":
                    return int(job)
                statuses.append(status)
        if statuses and all(s == "failure" for s in statuses):
            raise RuntimeError("Campo non risolto da Astrometry.net.")
        time.sleep(max(0.0, min(4.0, deadline - time.monotonic())))
    raise TimeoutError("Astrometry.net sta ancora elaborando la richiesta.")


def _nova_objects(records, image_size):
    # L'API proietta con radec2pixelxy (coordinate FITS), senza trasformazioni
    # successive. Invertiamo esattamente la mappa usata per inviare i centroidi.
    width, height = image_size
    objects = []
    for row in records:
        if not isinstance(row, dict) or not isinstance(row.get("names"), list):
            continue
        try:
            x = float(row["pixelx"]) - 1.0
            y = height - float(row["pixely"])
        except (KeyError, ValueError, TypeError):
            continue
        if not (0 <= x < width and 0 <= y < height):
            continue
        names = [s.strip() for s in row["names"] if isinstance(s, str) and s.strip()]
        if not names:
            continue
        # Keep aliases in the report. Use Messier designations first on the map.
        label = next((s for s in names if s.upper().startswith("M")
                      and s[1:].strip().isdigit()), names[0])
        objects.append({"x": x, "y": y, "name": label, "aliases": names,
                        "type": str(row.get("type", ""))})
    return objects


def annotate_online(image, sources, api_key, progress=print):
    """Mappa del campo. Chiamare soltanto dopo la scelta esplicita dell'utente.

    sources: coppie (x, y) ordinate per luminosità, origine PIL in alto a sinistra,
    sulla stessa griglia pixel della foto da annotare. Trasmette al massimo 350
    posizioni e le dimensioni. La chiave API resta in memoria per questa chiamata.
    """
    key = api_key.strip()
    if not key:
        raise ValueError("Occorre la chiave API del proprio account Astrometry.net.")
    width, height = image.size
    xs, ys = [], []
    for x, y in sources:
        if 0 <= x < width and 0 <= y < height:
            xs.append(round(float(x) + 1, 3))
            ys.append(round(height - float(y), 3))
        if len(xs) == 350:
            break
    if len(xs) < 12:
        raise ValueError("Meno di 12 stelle misurabili per identificare il campo.")
    deadline = time.monotonic() + 150
    progress("Identificazione con Astrometry.net...")
    session = _nova_json("login", deadline, {"apikey": key}).get("session")
    if not session:
        raise RuntimeError("Accesso negato: verificare la chiave API.")
    response = _nova_json("url_upload", deadline, {
        "session": session, "x": xs, "y": ys,
        "image_width": width, "image_height": height, "crpix_center": True,
        "allow_commercial_use": "n", "allow_modifications": "n", "publicly_visible": "n",
    })
    if not response.get("subid"):
        raise RuntimeError("Astrometry.net non ha assegnato un numero alla richiesta.")
    sub = int(response["subid"])
    try:
        job = _nova_job(sub, deadline, progress)
        cal = _nova_json("jobs/%d/calibration/" % job, deadline)
        ra, dec, scale = float(cal["ra"]), float(cal["dec"]), float(cal["pixscale"])
        if not (0 <= ra <= 360 and -90 <= dec <= 90 and math.isfinite(scale) and scale > 0):
            raise ValueError("Calibrazione astrometrica incoerente.")
    except (RuntimeError, OSError, ValueError, TypeError, KeyError) as exc:
        raise RuntimeError("%s Richiesta %d: https://nova.astrometry.net/status/%d"
                           % (exc, sub, sub)) from exc
    status = "available"
    try:
        catalog = _nova_json("jobs/%d/annotations/" % job, deadline)["annotations"]
        if not isinstance(catalog, list):
            raise ValueError("Catalogo non valido.")
        objects = _nova_objects(catalog, image.size)
    except (RuntimeError, OSError, ValueError, KeyError):
        objects, status = [], "unavailable"
    info = {"service": "Astrometry.net", "submission_id": sub, "job_id": job,
            "ra_deg": ra, "dec_deg": dec, "arcsec_per_pixel": scale,
            "source_count": len(xs), "image_width": width, "image_height": height,
            "catalogue_status": status, "objects": objects}
    return _nova_draw_map(image, info), info
