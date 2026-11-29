import csv
import os
import unicodedata
from urllib.parse import quote, quote_plus

APP_URL = "https://storecheck-ai.streamlit.app/"
ARCHIVO_SALIDA = "contactos_linkedin_listos.csv"


def normalizar(texto):
    if not texto:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    ).lower().strip()


def detectar_lang_app(pais):
    """Coincide con los valores que espera resolve_language_name() en app.py."""
    p = normalizar(pais)
    if any(k in p for k in ["argentina", "mexico", "espana", "colombia", "chile", "peru", "uruguay", "ecuador", "latinoamerica"]):
        return "Español"
    if any(k in p for k in ["brasil", "brazil", "portugal"]):
        return "Português"
    if any(k in p for k in ["italia", "italy"]):
        return "Italiano"
    if any(k in p for k in ["francia", "france", "belgica", "belgium"]):
        return "Français"
    return "English"


def limpiar_web(web):
    w = (web or "").strip().lower()
    for pref in ("https://", "http://", "www."):
        if w.startswith(pref):
            w = w[len(pref):]
    return w.split("/")[0].strip()


def armar_nota(nombre, web):
    saludo = nombre.strip().split()[0] if nombre and nombre.strip().lower() not in ("", "equipo", "emprendedor") else ""
    inicio = f"¡Hola {saludo}!" if saludo else "¡Hola!"
    nota = (
        f"{inicio} Vi {web} y noté un par de detalles de fricción en el checkout "
        f"que pueden frenar ventas. Si te sirve, te paso un pantallazo rápido sin compromiso."
    )
    return nota[:295]


def armar_dm(nombre, web, pais):
    saludo = nombre.strip().split()[0] if nombre and nombre.strip().lower() not in ("", "equipo", "emprendedor") else ""
    inicio = f"¡Gracias por conectar, {saludo}!" if saludo else "¡Gracias por conectar!"
    lang_app = detectar_lang_app(pais)
    url_directa = f"{APP_URL}?store={quote(f'https://{web}', safe='')}&lang={quote(lang_app, safe='')}"
    return (
        f"{inicio} Te dejé el diagnóstico preliminar de {web} listo acá "
        f"para que lo veas directo: {url_directa}"
    )


def preparar_tanda(archivo_entrada="prospectos_storecheck.csv"):
    if not os.path.exists(archivo_entrada):
        print(f"No encontré {archivo_entrada}")
        return

    filas = []
    with open(archivo_entrada, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            r = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items() if k}
            web = limpiar_web(r.get("web") or r.get("sitio") or "")
            if not web:
                continue

            nombre = r.get("nombre") or "Equipo"
            pais = r.get("pais") or "Latinoamérica"
            linkedin_url = r.get("linkedin") or r.get("perfil_linkedin") or ""

            if not linkedin_url:
                marca = web.split(".")[0]
                q = f'site:linkedin.com/in/ ("founder" OR "fundador" OR "owner" OR "dueño" OR "ecommerce") "{marca}"'
                linkedin_url = f"https://www.google.com/search?q={quote_plus(q)}"

            filas.append({
                "nombre": nombre,
                "web": web,
                "pais": pais,
                "linkedin": linkedin_url,
                "nota_conexion": armar_nota(nombre, web),
                "dm_post_aceptacion": armar_dm(nombre, web, pais),
            })

    with open(ARCHIVO_SALIDA, mode="w", encoding="utf-8-sig", newline="") as f:
        campos = ["nombre", "web", "pais", "linkedin", "nota_conexion", "dm_post_aceptacion"]
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(filas)

    print(f"Listo: {len(filas)} contactos guardados en {ARCHIVO_SALIDA}")


if __name__ == "__main__":
    preparar_tanda()
