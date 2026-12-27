#!/usr/bin/env python3
"""
Recolector automático de licitaciones (Ruta Automática Real) - Ámbito España.
Lee feeds públicos ATOM (PLACSP), sigue paginación (rel="next"), filtra:
  - Convocatorias anunciadas / publicadas (ContractFolderStatusCode == "PUB")
  - En plazo de presentación de ofertas (fecha límite >= hoy en UTC/CET)
  - Contratos menores (art. 118 LCSP) del sector construcción (arts. 13, 16, 17, 18)
Extrae CCAA, provincia y nivel administrativo (estatal / autonomico / local / no_especificado).
Salida: expedientes_espana.json compatible con el Módulo 1.
"""

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.request import Request, urlopen

PLACSP_ATOM_URL = (
    "https://contrataciondelestado.es/sindicacion/sindicacion_643/"
    "licitacionesPerfilesContratanteCompleto3.atom"
)

CPV_OBRAS = ("45",)
CPV_SERVICIOS_TEC = ("71", "50", "90")
CPV_SUMINISTROS_CONST = ("44", "42", "31")

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "cbc": "urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2",
    "cbc-place": "urn:dgpe:names:draft:codice:schema:xsd:CommonPlaceExtensionComponents-2",
}

NUTS_MAP = {
    "ES61": ("Andalucía", "Andalucía"),
    "ES611": ("Andalucía", "Almería"),
    "ES612": ("Andalucía", "Cádiz"),
    "ES613": ("Andalucía", "Córdoba"),
    "ES614": ("Andalucía", "Granada"),
    "ES615": ("Andalucía", "Huelva"),
    "ES616": ("Andalucía", "Jaén"),
    "ES617": ("Andalucía", "Málaga"),
    "ES618": ("Andalucía", "Sevilla"),
    "ES24": ("Aragón", "Aragón"),
    "ES241": ("Aragón", "Huesca"),
    "ES242": ("Aragón", "Teruel"),
    "ES243": ("Aragón", "Zaragoza"),
    "ES12": ("Asturias", "Asturias"),
    "ES120": ("Asturias", "Asturias"),
    "ES53": ("Illes Balears", "Illes Balears"),
    "ES70": ("Canarias", "Canarias"),
    "ES703": ("Canarias", "Las Palmas"),
    "ES704": ("Canarias", "Santa Cruz de Tenerife"),
    "ES13": ("Cantabria", "Cantabria"),
    "ES130": ("Cantabria", "Cantabria"),
    "ES42": ("Castilla-La Mancha", "Castilla-La Mancha"),
    "ES421": ("Castilla-La Mancha", "Albacete"),
    "ES422": ("Castilla-La Mancha", "Ciudad Real"),
    "ES423": ("Castilla-La Mancha", "Cuenca"),
    "ES424": ("Castilla-La Mancha", "Guadalajara"),
    "ES425": ("Castilla-La Mancha", "Toledo"),
    "ES41": ("Castilla y León", "Castilla y León"),
    "ES411": ("Castilla y León", "Ávila"),
    "ES412": ("Castilla y León", "Burgos"),
    "ES413": ("Castilla y León", "León"),
    "ES414": ("Castilla y León", "Palencia"),
    "ES415": ("Castilla y León", "Salamanca"),
    "ES416": ("Castilla y León", "Segovia"),
    "ES417": ("Castilla y León", "Soria"),
    "ES418": ("Castilla y León", "Valladolid"),
    "ES419": ("Castilla y León", "Zamora"),
    "ES51": ("Cataluña", "Cataluña"),
    "ES511": ("Cataluña", "Barcelona"),
    "ES512": ("Cataluña", "Girona"),
    "ES513": ("Cataluña", "Lleida"),
    "ES514": ("Cataluña", "Tarragona"),
    "ES52": ("Comunitat Valenciana", "Comunitat Valenciana"),
    "ES521": ("Comunitat Valenciana", "Alicante"),
    "ES522": ("Comunitat Valenciana", "Castellón"),
    "ES523": ("Comunitat Valenciana", "Valencia"),
    "ES43": ("Extremadura", "Extremadura"),
    "ES431": ("Extremadura", "Badajoz"),
    "ES432": ("Extremadura", "Cáceres"),
    "ES11": ("Galicia", "Galicia"),
    "ES111": ("Galicia", "A Coruña"),
    "ES112": ("Galicia", "Lugo"),
    "ES113": ("Galicia", "Ourense"),
    "ES114": ("Galicia", "Pontevedra"),
    "ES30": ("Comunidad de Madrid", "Madrid"),
    "ES300": ("Comunidad de Madrid", "Madrid"),
    "ES62": ("Región de Murcia", "Región de Murcia"),
    "ES620": ("Región de Murcia", "Murcia"),
    "ES22": ("Navarra", "Navarra"),
    "ES220": ("Navarra", "Navarra"),
    "ES21": ("País Vasco", "País Vasco"),
    "ES211": ("País Vasco", "Álava"),
    "ES212": ("País Vasco", "Guipúzcoa"),
    "ES213": ("País Vasco", "Vizcaya"),
    "ES23": ("La Rioja", "La Rioja"),
    "ES230": ("La Rioja", "La Rioja"),
    "ES63": ("Ceuta", "Ceuta"),
    "ES64": ("Melilla", "Melilla"),
}

PROVINCIAS_A_CCAA = {
    "Almería": "Andalucía", "Cádiz": "Andalucía", "Córdoba": "Andalucía", "Granada": "Andalucía",
    "Huelva": "Andalucía", "Jaén": "Andalucía", "Málaga": "Andalucía", "Sevilla": "Andalucía",
    "Huesca": "Aragón", "Teruel": "Aragón", "Zaragoza": "Aragón",
    "Asturias": "Asturias", "Illes Balears": "Illes Balears",
    "Las Palmas": "Canarias", "Santa Cruz de Tenerife": "Canarias",
    "Cantabria": "Cantabria",
    "Albacete": "Castilla-La Mancha", "Ciudad Real": "Castilla-La Mancha", "Cuenca": "Castilla-La Mancha",
    "Guadalajara": "Castilla-La Mancha", "Toledo": "Castilla-La Mancha",
    "Ávila": "Castilla y León", "Burgos": "Castilla y León", "León": "Castilla y León",
    "Palencia": "Castilla y León", "Salamanca": "Castilla y León", "Segovia": "Castilla y León",
    "Soria": "Castilla y León", "Valladolid": "Castilla y León", "Zamora": "Castilla y León",
    "Barcelona": "Cataluña", "Girona": "Cataluña", "Lleida": "Cataluña", "Tarragona": "Cataluña",
    "Alicante": "Comunitat Valenciana", "Castellón": "Comunitat Valenciana", "Valencia": "Comunitat Valenciana",
    "Badajoz": "Extremadura", "Cáceres": "Extremadura",
    "A Coruña": "Galicia", "Lugo": "Galicia", "Ourense": "Galicia", "Pontevedra": "Galicia",
    "Madrid": "Comunidad de Madrid", "Murcia": "Región de Murcia", "Navarra": "Navarra",
    "Álava": "País Vasco", "Guipúzcoa": "País Vasco", "Vizcaya": "País Vasco",
    "La Rioja": "La Rioja", "Ceuta": "Ceuta", "Melilla": "Melilla",
}


def clasificar_lcsp(cpv: str, importe: float, titulo: str):
    """Clasifica según arts. 13, 16, 17, 18 y 118 LCSP."""
    t = titulo.lower()
    if any(k in t for k in ("proyecto", "dirección facultativa", "direccion facultativa", "ess", "ebss", "seguridad y salud", "css")):
        if 0 < importe < 15000:
            return "servicios_15k", "Menor · Servicios · art. 17 (< 15.000 €)", 15000
    if cpv.startswith(CPV_OBRAS) and 0 < importe < 40000:
        return "obras_40k", "Menor · Obras · art. 13 (< 40.000 €)", 40000
    if cpv.startswith(CPV_SERVICIOS_TEC) and 0 < importe < 15000:
        return "servicios_15k", "Menor · Servicios · art. 17 (< 15.000 €)", 15000
    if cpv.startswith(CPV_SUMINISTROS_CONST) and 0 < importe < 15000:
        return "suministros_15k", "Menor · Suministros · art. 16 (< 15.000 €)", 15000
    return None, None, None


def extraer_organo(entry) -> str:
    """Extrae el nombre real del órgano de contratación del XML; si no existe, devuelve 'No especificado'."""
    rutas = (
        ".//cac:LocatedContractingParty/cac:Party/cac:PartyName/cbc:Name",
        ".//cac:ContractingParty/cac:Party/cac:PartyName/cbc:Name",
        ".//cac:Party/cac:PartyName/cbc:Name",
    )
    for ruta in rutas:
        el = entry.find(ruta, NS)
        if el is not None and el.text and el.text.strip():
            return el.text.strip()
    return "No especificado"


def inferir_nivel_administrativo(organo: str, ccaa: str, municipio: str) -> tuple[str, str]:
    """Determina el ámbito administrativo real sin forzar 'estatal' por venir de PLACSP."""
    texto = f"{organo} {ccaa} {municipio}".lower()

    if any(k in texto for k in (
        "ayuntamiento", "diputación", "diputacion", "cabildo", "consell",
        "mancomunidad", "concell", "ajuntament", "udala", "municipal", "local"
    )):
        return "local", "Local"

    if any(k in texto for k in (
        "generalitat", "xunta", "govern", "junta de ", "gobierno de ",
        "comunidad de madrid", "principado de asturias", "región de murcia",
        "region de murcia", "servicio salud", "consejería", "consejeria",
        "autonómico", "autonomico"
    )):
        return "autonomico", "Autonómico"

    if any(k in texto for k in (
        "ministerio", "dirección general", "direccion general", "subdirección",
        "adif", "renfe", "aena", "enaire", "seguridad social", "defensa",
        "interior", "hacienda", "estado", "delegación del gobierno", "delegacion del gobierno"
    )):
        return "estatal", "Estatal"

    return "no_especificado", "Sin clasificar"


def extraer_territorio(entry):
    """Intenta resolver (ccaa, provincia, municipio) desde NUTS/CountrySubentity/CityName."""
    ccaa = ""
    provincia = "España"
    municipio = "Ver expediente"

    for el in (
        entry.findall(".//cac:RealizedLocation/cac:Address/cbc:CountrySubentityCode", NS)
        + entry.findall(".//cac:LocatedContractingParty/cac:Party/cac:PostalAddress/cbc:CountrySubentityCode", NS)
    ):
        code = (el.text or "").strip().upper()
        if code in NUTS_MAP:
            ccaa, provincia = NUTS_MAP[code]
            break
        if code[:4] in NUTS_MAP:
            ccaa, provincia = NUTS_MAP[code[:4]]
            break

    sub_el = entry.find(".//cac:RealizedLocation/cac:Address/cbc:CountrySubentity", NS)
    if sub_el is not None and sub_el.text:
        cand = sub_el.text.strip()
        if cand in PROVINCIAS_A_CCAA:
            provincia = cand
            ccaa = PROVINCIAS_A_CCAA[cand]

    city_el = entry.find(".//cac:RealizedLocation/cac:Address/cbc:CityName", NS)
    if city_el is not None and city_el.text:
        municipio = city_el.text.strip()

    return ccaa, provincia, municipio


def parse_fecha_limite(entry):
    """Devuelve (fecha_str, es_vigente_bool)."""
    end_date_el = entry.find(".//cac:TenderSubmissionDeadlinePeriod/cbc:EndDate", NS)
    end_time_el = entry.find(".//cac:TenderSubmissionDeadlinePeriod/cbc:EndTime", NS)
    if end_date_el is None or not end_date_el.text:
        return "", False

    date_str = end_date_el.text.strip()
    time_str = (end_time_el.text or "23:59:59").strip() if end_time_el is not None else "23:59:59"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", date_str)
    if not m:
        return date_str, False
    ymd = m.group(1)
    try:
        dt = datetime.fromisoformat(f"{ymd}T{time_str[:8]}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        return f"{ymd} {time_str[:5]}", dt >= now
    except ValueError:
        hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return ymd, ymd >= hoy


def fetch_xml(url: str, timeout: int = 30) -> bytes:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (LicitacionBot/2.0)"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def recolectar(max_pages: int = 3, max_items_per_page: int = 200, solo_en_plazo: bool = True):
    url = PLACSP_ATOM_URL
    resultados = []
    vistas = set()
    pages = 0

    while url and pages < max_pages:
        pages += 1
        root = ET.fromstring(fetch_xml(url))

        for entry in root.findall("atom:entry", NS)[:max_items_per_page]:
            exp_id = (entry.findtext("atom:id", "", NS) or "").split("/")[-1]
            if not exp_id or exp_id in vistas:
                continue
            vistas.add(exp_id)

            status_code = (entry.findtext(".//cbc-place:ContractFolderStatusCode", "", NS) or "").strip().upper()
            if status_code and status_code != "PUB":
                continue

            fecha_limite, en_plazo = parse_fecha_limite(entry)
            if solo_en_plazo and not en_plazo:
                continue

            titulo = (entry.findtext("atom:title", "", NS) or "").strip()
            resumen = (entry.findtext("atom:summary", "", NS) or "").strip()
            link_el = entry.find("atom:link", NS)
            exp_url = link_el.attrib.get("href", "") if link_el is not None else ""

            cpv = ""
            for cpv_el in entry.findall(".//cbc:ItemClassificationCode", NS):
                if cpv_el.text:
                    cpv = cpv_el.text.strip()
                    break

            importe = 0.0
            amt_el = entry.find(".//cbc:TaxExclusiveAmount", NS)
            if amt_el is not None and amt_el.text:
                try:
                    importe = float(amt_el.text.strip())
                except ValueError:
                    importe = 0.0

            organo = extraer_organo(entry)

            regimen, regimen_label, umbral = clasificar_lcsp(cpv, importe, f"{titulo} {resumen}")
            if not regimen:
                continue

            ccaa, provincia, municipio = extraer_territorio(entry)
            nivel, nivel_label = inferir_nivel_administrativo(organo, ccaa, municipio)

            resultados.append({
                "id": exp_id,
                "estado": status_code or "PUB",
                "enPlazo": en_plazo,
                "cpv": cpv or "Sin CPV",
                "nivel": nivel,
                "nivelLabel": nivel_label,
                "regimen": regimen,
                "regimenLabel": regimen_label,
                "umbralReferencia": umbral,
                "organo": organo,
                "municipio": municipio,
                "provincia": provincia,
                "ccaa": ccaa,
                "objeto": titulo or resumen[:180],
                "pbl": importe,
                "fechaLimite": fecha_limite or "Verificar en fuente",
                "source": "PLACSP ATOM (PUB)",
                "url": exp_url,
            })

        next_el = root.find("atom:link[@rel='next']", NS)
        url = next_el.attrib.get("href", "") if next_el is not None else ""

    out_file = "expedientes_espana.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)

    print(f"[{datetime.now(timezone.utc).isoformat()}] Páginas: {pages} · Exportados {len(resultados)} expedientes PUB en plazo a {out_file}")


if __name__ == "__main__":
    recolectar(max_pages=3, max_items_per_page=200, solo_en_plazo=True)
