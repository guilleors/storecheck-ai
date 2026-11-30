import os
import re
import csv
import time
import requests
from bs4 import BeautifulSoup

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

ARCHIVO_MAESTRO = "prospectos_storecheck.csv"
HUNTER_API_KEY = os.getenv("HUNTER_API_KEY")  # Opcional
SERPER_API_KEY = os.getenv("SERPER_API_KEY")  # Gratis en serper.dev
CAMPOS_MAESTRO = ["nombre", "email", "web", "pais", "linkedin"]

OBJETIVOS_GLOBALES = [
    # --- AMÉRICA ---
    {"pais": "América del Norte (US/CA)", "query": '"Powered by Shopify" OR "WooCommerce" "add to cart" site:.com OR site:.ca'},
    {"pais": "Latinoamérica Hispana", "query": '"Powered by Shopify" OR "Tiendanube" "carrito" OR "comprar" site:.mx OR site:.co OR site:.cl OR site:.ar OR site:.pe'},
    {"pais": "Brasil", "query": '"Powered by Shopify" "adicionar ao carrinho" site:.br OR site:.com.br'},

    # --- EUROPA ---
    {"pais": "Europa Occidental (UK/IE)", "query": '"Powered by Shopify" "add to cart" site:.co.uk OR site:.ie'},
    {"pais": "Europa Continental (FR/DE/ES/IT)", "query": '"Powered by Shopify" "ajouter au panier" OR "in den Warenkorb" OR "añadir al carrito" site:.fr OR site:.de OR site:.es OR site:.it'},
    {"pais": "Europa del Norte / Nórdicos", "query": '"Powered by Shopify" "lägg i varukorg" OR "køb" site:.se OR site:.dk OR site:.no OR site:.fi'},

    # --- ASIA ---
    {"pais": "Asia Oriental (JP/KR/CN/TW)", "query": '"Powered by Shopify" "add to cart" OR "カートに入れる" OR "장바구니" site:.jp OR site:.kr OR site:.tw'},
    {"pais": "Sudeste Asiático & India (SG/IN/MY)", "query": '"Powered by Shopify" "add to cart" site:.sg OR site:.in OR site:.my OR site:.id'},
    {"pais": "Medio Oriente (AE/SA)", "query": '"Powered by Shopify" "add to cart" OR "أضف إلى السلة" site:.ae OR site:.sa'},

    # --- ÁFRICA ---
    {"pais": "África Subsahariana y del Sur (ZA/NG/KE)", "query": '"Powered by Shopify" "add to cart" site:.za OR site:.ng OR site:.ke'},
    {"pais": "África del Norte (EG/MA)", "query": '"Powered by Shopify" "add to cart" site:.eg OR site:.ma'},

    # --- OCEANÍA ---
    {"pais": "Oceanía (AU/NZ)", "query": '"Powered by Shopify" "add to cart" site:.au OR site:.nz'}
]


def asegurar_cabecera_csv():
    """Si prospectos_storecheck.csv existe sin la columna 'linkedin', actualiza la cabecera conservando filas."""
    if not os.path.exists(ARCHIVO_MAESTRO) or os.path.getsize(ARCHIVO_MAESTRO) == 0:
        return

    with open(ARCHIVO_MAESTRO, mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames and "linkedin" in [c.strip().lower() for c in reader.fieldnames]:
            return
        filas_previas = list(reader)

    with open(ARCHIVO_MAESTRO, mode="w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_MAESTRO)
        writer.writeheader()
        for fila in filas_previas:
            writer.writerow({
                "nombre": fila.get("nombre", ""),
                "email": fila.get("email", ""),
                "web": fila.get("web", ""),
                "pais": fila.get("pais", ""),
                "linkedin": "",
            })


def cargar_webs_existentes():
    """Evita volver a raspar dominios que ya están en la base maestra"""
    if not os.path.exists(ARCHIVO_MAESTRO):
        return set()
    with open(ARCHIVO_MAESTRO, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return {limpiar_dominio(row["web"]) for row in reader if row.get("web") and limpiar_dominio(row["web"])}


def guardar_lead_maestro(nombre, email, web, pais, linkedin=""):
    """Guarda el contacto listo para batch_auditor.py y outreach en LinkedIn"""
    asegurar_cabecera_csv()
    existe = os.path.exists(ARCHIVO_MAESTRO) and os.path.getsize(ARCHIVO_MAESTRO) > 0
    with open(ARCHIVO_MAESTRO, mode="a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_MAESTRO)
        if not existe:
            writer.writeheader()
        writer.writerow({
            "nombre": nombre,
            "email": email,
            "web": web,
            "pais": pais,
            "linkedin": linkedin
        })


def limpiar_dominio(url):
    """Extrae el dominio base limpio sin protocolo, www., rutas ni puertos"""
    if not url:
        return ""
    dominio = re.sub(r"^https?://(www\.)?", "", str(url).strip(), flags=re.IGNORECASE)
    dominio = dominio.split("/")[0].split("?")[0].split(":")[0].lower().strip().strip(".")
    if "." not in dominio or len(dominio) < 4:
        return ""
    return dominio


def es_email_valido(mail_limpio, patron_email, basura):
    if not re.match(patron_email, mail_limpio):
        return False
    if any(b in mail_limpio for b in basura):
        return False
    if mail_limpio.startswith(("noreply@", "no-reply@", "mailer-daemon@", "postmaster@")):
        return False
    return True


def limpiar_url_linkedin(href):
    """Normaliza una URL de LinkedIn eliminando query strings o fragmentos"""
    if not href:
        return ""
    url = href.strip().split("?")[0].split("#")[0].rstrip("/")
    if url.startswith("//"):
        url = "https:" + url
    elif not url.startswith("http"):
        return ""
    return url


def extraer_linkedin_de_paginas(paginas_html):
    """
    Busca enlaces a LinkedIn en el HTML descargado.
    Prioriza perfiles personales (/in/) sobre páginas de empresa (/company/).
    """
    perfil_in = ""
    perfil_company = ""

    for html_doc in paginas_html:
        soup = BeautifulSoup(html_doc, "html.parser")
        for a in soup.find_all("a", href=True):
            href = limpiar_url_linkedin(a["href"])
            href_lower = href.lower()
            if "linkedin.com/in/" in href_lower and not perfil_in:
                perfil_in = href
            elif "linkedin.com/company/" in href_lower and not perfil_company:
                perfil_company = href

        if not perfil_in and not perfil_company:
            coincidencias = re.findall(
                r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|company)/[a-zA-Z0-9\-_%]+",
                html_doc,
                flags=re.IGNORECASE,
            )
            for match in coincidencias:
                url_limpia = limpiar_url_linkedin(match)
                if "/in/" in url_limpia.lower() and not perfil_in:
                    perfil_in = url_limpia
                elif "/company/" in url_limpia.lower() and not perfil_company:
                    perfil_company = url_limpia

    return perfil_in or perfil_company


def validar_tienda_y_extraer_datos(dominio):
    """
    1) Verifica que el sitio sea una tienda online real.
    2) Si es tienda real, busca email público y enlace de LinkedIn en home y páginas internas.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    }
    patron_email = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    patron_busqueda = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    basura = ["sentry.io", "wixpress.com", "example.com", "shopify.com", "domain.com", ".png", ".jpg", ".jpeg", ".webp", ".svg"]

    try:
        resp_home = requests.get(f"https://{dominio}", headers=headers, timeout=8)
        if resp_home.status_code != 200:
            return False, None, ""
    except Exception:
        return False, None, ""

    html_lower = resp_home.text.lower()

    senales_plataforma = [
        "cdn.shopify.com",
        "shopify.theme",
        "woocommerce",
        "wc-block",
        "tiendanube",
        "nuvemshop",
        "prestashop",
        "magento",
        "vtex",
        "bigcommerce"
    ]
    senales_compra = [
        "add-to-cart",
        "add_to_cart",
        "single_add_to_cart_button",
        "/cart",
        "/carrito",
        "/checkout",
        "/collections/",
        "/product/",
        "/producto/",
        "añadir al carrito",
        "agregar al carrito",
        "adicionar ao carrinho",
        "ajouter au panier",
        "in den warenkorb"
    ]

    es_tienda = any(s in html_lower for s in senales_plataforma) or sum(1 for s in senales_compra if s in html_lower) >= 2
    if not es_tienda:
        return False, None, ""

    paginas_html = [resp_home.text]
    rutas_internas = [
        "/contact",
        "/contacto",
        "/pages/contact",
        "/pages/contacto",
        "/about",
        "/about-us",
        "/nosotros",
        "/quienes-somos",
        "/pages/about",
        "/pages/nosotros",
        "/aviso-legal",
        "/policies/contact-information"
    ]

    for ruta in rutas_internas:
        try:
            r = requests.get(f"https://{dominio}{ruta}", headers=headers, timeout=6)
            if r.status_code == 200:
                paginas_html.append(r.text)
        except Exception:
            continue

    email_encontrado = None
    for html_doc in paginas_html:
        soup = BeautifulSoup(html_doc, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.lower().startswith("mailto:"):
                mail_limpio = href.split(":", 1)[1].split("?")[0].strip().lower()
                if es_email_valido(mail_limpio, patron_email, basura):
                    email_encontrado = mail_limpio
                    break
        if email_encontrado:
            break

        texto = soup.get_text(" ")
        encontrados = re.findall(patron_busqueda, texto)
        for mail in encontrados:
            mail_limpio = mail.lower().strip()
            if es_email_valido(mail_limpio, patron_email, basura):
                email_encontrado = mail_limpio
                break
        if email_encontrado:
            break

    linkedin_encontrado = extraer_linkedin_de_paginas(paginas_html)
    return True, email_encontrado, linkedin_encontrado


def buscar_en_hunter(dominio):
    """Respaldo con API de Hunter.io si el scraping directo no halló mail"""
    if not HUNTER_API_KEY:
        return None, None
    url = f"https://api.hunter.io/v2/domain-search?domain={dominio}&api_key={HUNTER_API_KEY}&limit=1"
    try:
        r = requests.get(url, timeout=8)
        if r.status_code == 200:
            emails = r.json().get("data", {}).get("emails", [])
            if emails:
                dato = emails[0]
                nombre = dato.get("first_name") or "Equipo"
                return nombre, dato.get("value")
    except Exception:
        pass
    return None, None


def buscar_urls_serper(query, max_resultados=5):
    """Consulta la API de Serper.dev y devuelve una lista de URLs."""
    headers = {
        "X-API-KEY": SERPER_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {"q": query, "num": max_resultados}
    resp = requests.post("https://google.serper.dev/search", headers=headers, json=payload, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    return [item.get("link", "") for item in data.get("organic", []) if item.get("link")]


def ejecutar_recoleccion(resultados_por_pais=5):
    asegurar_cabecera_csv()
    webs_vistas = cargar_webs_existentes()
    emails_vistos = set()
    print("🚀 Iniciando recolección autónoma global de tiendas (5 continentes)...\n")

    if not SERPER_API_KEY:
        print("ℹ️ Tip: definí SERPER_API_KEY en el entorno para búsquedas rápidas sin bloqueos.\n")

    for obj in OBJETIVOS_GLOBALES:
        pais = obj["pais"]
        query = obj["query"]
        print(f"🌍 Rastreando tiendas en {pais}...")

        try:
            if SERPER_API_KEY:
                urls = buscar_urls_serper(query, max_resultados=resultados_por_pais)
            else:
                with DDGS() as ddgs:
                    urls = [r.get("href", "") for r in ddgs.text(query, max_results=resultados_por_pais)]
        except Exception as e:
            print(f"⚠️ Error en búsqueda para {pais}: {e}")
            continue

        for url in urls:
            dominio = limpiar_dominio(url)

            if not dominio or dominio in webs_vistas:
                continue
            webs_vistas.add(dominio)

            print(f"   🔎 Analizando {dominio}...")
            es_tienda, email, linkedin = validar_tienda_y_extraer_datos(dominio)

            if not es_tienda:
                print(f"   ⏭️ Descartado ({dominio} no parece una tienda con carrito activo)")
                time.sleep(1.0)
                continue

            nombre = "Equipo"
            if not email:
                nombre_hunter, email_hunter = buscar_en_hunter(dominio)
                if email_hunter:
                    nombre = nombre_hunter
                    email = email_hunter

            if email or linkedin:
                email_norm = email.strip().lower() if email else ""
                if email_norm and email_norm in emails_vistos:
                    print(f"   ⏭️ Email duplicado en esta corrida ({email_norm})")
                    continue
                if email_norm:
                    emails_vistos.add(email_norm)

                info_extra = []
                if email_norm:
                    info_extra.append(f"Email: {email_norm}")
                if linkedin:
                    info_extra.append(f"LinkedIn: {linkedin}")

                print(f"   ✅ ¡Lead capturado! {' | '.join(info_extra)} ({pais})")
                guardar_lead_maestro(nombre, email_norm, dominio, pais, linkedin)
            else:
                print(f"   ❌ Tienda verificada, pero sin email ni LinkedIn visible en {dominio}")

            time.sleep(1.5)

    print(f"\n🏁 Recolección terminada. Base actualizada en '{ARCHIVO_MAESTRO}'.")


if __name__ == "__main__":
    ejecutar_recoleccion(resultados_por_pais=5)
