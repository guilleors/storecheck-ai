import csv
import os
import re
import time
from duckduckgo_search import DDGS

ARCHIVO_SALIDA = "leads_linkedin.csv"

CONSULTAS_LINKEDIN = [
    'site:linkedin.com/in/ ("founder" OR "ceo" OR "owner") ("ecommerce" OR "e-commerce") ("shopify" OR "woocommerce")',
    'site:linkedin.com/in/ ("fundador" OR "dueño" OR "director") ("ecommerce" OR "tienda online") ("shopify" OR "tiendanube")',
    'site:linkedin.com/in/ ("head of ecommerce" OR "ecommerce manager") ("retail" OR "checkout" OR "conversion")',
    'site:linkedin.com/in/ ("founder" OR "co-founder") ("dtc" OR "direct to consumer") ("store" OR "shop")',
]


def cargar_urls_existentes(ruta):
    if not os.path.exists(ruta):
        return set()
    with open(ruta, mode="r", encoding="utf-8-sig") as f:
        return {row.get("linkedin", "").strip().lower() for row in csv.DictReader(f) if row.get("linkedin")}


def limpiar_url_linkedin(url):
    if not url:
        return ""
    u = url.split("?")[0].strip().rstrip("/")
    if "linkedin.com/in/" not in u.lower():
        return ""
    return u


def extraer_nombre_de_titulo(titulo):
    if not titulo:
        return ""
    # En resultados de LinkedIn suele venir "Nombre Apellido - Cargo - LinkedIn"
    limpio = re.split(r"\s+[-|–]\s+", titulo.strip())[0].strip()
    if limpio.lower() in ("linkedin", "iniciar sesión", "log in"):
        return ""
    return limpio


def guardar_leads(filas, ruta):
    existe = os.path.exists(ruta) and os.path.getsize(ruta) > 0
    campos = ["nombre", "linkedin", "titulo_resultado", "consulta", "resumen"]
    with open(ruta, mode="a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        if not existe:
            writer.writeheader()
        writer.writerows(filas)


def recolectar_linkedin(max_por_consulta=30):
    vistas = cargar_urls_existentes(ARCHIVO_SALIDA)
    nuevas = []

    with DDGS() as ddgs:
        for q in CONSULTAS_LINKEDIN:
            print(f"Buscando: {q}")
            try:
                resultados = list(ddgs.text(q, max_results=max_por_consulta))
            except Exception as e:
                print(f"Error en consulta: {e}")
                continue

            lote_q = []
            for r in resultados:
                url = limpiar_url_linkedin(r.get("href", ""))
                if not url or url.lower() in vistas:
                    continue
                vistas.add(url.lower())
                titulo = (r.get("title") or "").strip()
                fila = {
                    "nombre": extraer_nombre_de_titulo(titulo),
                    "linkedin": url,
                    "titulo_resultado": titulo,
                    "consulta": q,
                    "resumen": (r.get("body") or "").strip(),
                }
                nuevas.append(fila)
                lote_q.append(fila)

            if lote_q:
                guardar_leads(lote_q, ARCHIVO_SALIDA)
            print(f"  -> {len(lote_q)} perfiles nuevos guardados.")
            time.sleep(2.0)

    print(f"Terminado. Total nuevos en esta corrida: {len(nuevas)} -> {ARCHIVO_SALIDA}")


if __name__ == "__main__":
    recolectar_linkedin(max_por_consulta=30)
