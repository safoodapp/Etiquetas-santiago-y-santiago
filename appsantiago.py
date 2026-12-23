"""
Etiquetas de Santiago y Santiago
Versión 2 (diciembre 2026) — SAFOOD

Qué hace:
- Lee la lista de productos de la hoja de Google (ETIQUETA.xlsx online). Si no puede,
  usa la copia local ETIQUETA.xlsx de esta misma carpeta.
- Busca la plantilla de cada producto (columna «plantilla», p. ej. «FT PESCADO FRESCO»)
  primero en la carpeta «6. ETIQUETADO» (la que se mantiene al día) y, si no la encuentra,
  en esta carpeta. Así, al modificar una FT en «6. ETIQUETADO» la app la usa directamente.
- Pide las fechas según el estado del producto, que se deduce del nombre de la plantilla:
    · FRESCO       → fecha de caducidad (manual)
    · DESCONGELADO → fecha de descongelación; caducidad = descongelación + 3 días
    · CONGELADO    → fecha de congelación y fecha de caducidad (manual)
- En productos de cría (acuicultura) no pide zona de captura ni arte de pesca.

Campos que rellena en las plantillas:
{{denominacion_comercial}} {{nombre_cientifico}} {{ingredientes}} {{forma_captura}}
{{zona_captura}} {{pais_origen}} {{arte_pesca}} {{lote}} {{fecha_descongelacion}}
{{fecha_congelacion}} {{fecha_caducidad}} {{metodo_produccion}}
"""

import io
import os
import re
import unicodedata
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st
from docxtpl import DocxTemplate

# -----------------------------------------------------------------------------
# Configuración
# -----------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))

# Hoja online con la lista de productos (la misma que usaba la versión anterior)
SHEET_ID = "1M-1zM8pxosv75N5gCtWaPkE1beQBOaMD"
SHEET_GID = "707739207"
SHEET_CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={SHEET_GID}"

# Copia local de respaldo
EXCEL_LOCAL = os.path.join(APP_DIR, "ETIQUETA.xlsx")
HOJA_LOCAL = "Santiago y Santiago"

# Carpetas donde buscar las plantillas, por orden de preferencia
CARPETAS_PLANTILLAS = [
    os.path.normpath(os.path.join(APP_DIR, "..", "6. ETIQUETADO")),
    APP_DIR,
]

DIAS_CADUCIDAD_DESCONGELADO = 3
FORMATO_FECHA = "%d/%m/%Y"
SIN_SELECCION = "Selecciona una opción"


# -----------------------------------------------------------------------------
# Utilidades
# -----------------------------------------------------------------------------
def normalizar(texto) -> str:
    """Mayúsculas, sin tildes y sin espacios sobrantes (para comparar nombres)."""
    texto = str(texto or "")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().upper()


def limpio(valor) -> str:
    """Convierte celdas vacías (NaN, None) en texto vacío."""
    if valor is None:
        return ""
    if isinstance(valor, float) and pd.isna(valor):
        return ""
    texto = str(valor).strip()
    return "" if texto.lower() == "nan" else texto


@st.cache_data(ttl=300)
def cargar_productos():
    """Devuelve (tabla, origen). Intenta la hoja online y, si falla, la copia local."""
    try:
        df = pd.read_csv(SHEET_CSV_URL)
        origen = "hoja online"
    except Exception:
        df = pd.read_excel(EXCEL_LOCAL, sheet_name=HOJA_LOCAL)
        origen = "copia local ETIQUETA.xlsx"
    df.columns = [str(c).strip() for c in df.columns]
    df = df[[c for c in df.columns if not c.lower().startswith("unnamed")]]
    return df, origen


def opciones(df, columna):
    if columna not in df.columns:
        return [SIN_SELECCION]
    valores = sorted({limpio(v) for v in df[columna] if limpio(v)})
    return [SIN_SELECCION] + valores


def buscar_plantilla(nombre_plantilla: str):
    """Busca «<nombre>.docx» en las carpetas de plantillas, sin importar mayúsculas,
    tildes ni espacios sobrantes. Si hay varias, devuelve la modificada más tarde."""
    objetivo = normalizar(nombre_plantilla)
    encontrados = []
    for carpeta in CARPETAS_PLANTILLAS:
        if not os.path.isdir(carpeta):
            continue
        for archivo in os.listdir(carpeta):
            base, ext = os.path.splitext(archivo)
            if ext.lower() == ".docx" and not archivo.startswith("~$") and normalizar(base) == objetivo:
                ruta = os.path.join(carpeta, archivo)
                encontrados.append(ruta)
        if encontrados:  # respeta el orden de preferencia de carpetas
            break
    if not encontrados:
        return None
    return max(encontrados, key=os.path.getmtime)


def plantillas_disponibles():
    nombres = set()
    for carpeta in CARPETAS_PLANTILLAS:
        if os.path.isdir(carpeta):
            for archivo in os.listdir(carpeta):
                if archivo.upper().startswith("FT") and archivo.lower().endswith(".docx"):
                    nombres.add(os.path.splitext(archivo)[0].strip())
    return sorted(nombres)


def estado_desde_plantilla(nombre_plantilla: str) -> str:
    n = normalizar(nombre_plantilla)
    if "DESCONGELADO" in n:
        return "descongelado"
    if "CONGELADO" in n:
        return "congelado"
    return "fresco"


def es_de_cria(forma: str) -> bool:
    f = normalizar(forma)
    return any(p in f for p in ["CRIA", "ACUICULTURA", "CULTIVO", "PISCIFACTOR"])


def nombre_archivo_seguro(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^A-Za-z0-9._-]+", "_", texto).strip("_")
    return texto or "ETIQUETA"


# -----------------------------------------------------------------------------
# Interfaz
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Etiquetas de Santiago y Santiago", layout="centered")

if "mostrar_formulario" not in st.session_state:
    st.session_state.mostrar_formulario = False

if not st.session_state.mostrar_formulario:
    st.markdown("<h1 style='text-align:center;'>Etiquetas de Santiago y Santiago</h1>", unsafe_allow_html=True)
    if st.button("➕ Nueva etiqueta"):
        st.session_state.mostrar_formulario = True
        st.rerun()
    st.stop()

try:
    df, origen_datos = cargar_productos()
except Exception as e:
    st.error(f"No se ha podido cargar la lista de productos (ni online ni local): {e}")
    st.stop()

st.header("🧾 Crear nueva etiqueta")
st.caption(f"Productos cargados desde: {origen_datos}")

productos = opciones(df, "denominacion_comercial")
producto = st.selectbox("Producto", productos)

nombre_cientifico = ""
ingredientes = ""
plantilla_nombre = ""
if producto != SIN_SELECCION:
    fila = df[df["denominacion_comercial"].map(limpio) == producto].iloc[0]
    nombre_cientifico = limpio(fila.get("nombre_cientifico"))
    ingredientes = limpio(fila.get("ingredientes"))
    plantilla_nombre = limpio(fila.get("plantilla"))

estado = estado_desde_plantilla(plantilla_nombre) if plantilla_nombre else ""
ruta_plantilla = buscar_plantilla(plantilla_nombre) if plantilla_nombre else None

if producto != SIN_SELECCION:
    if not plantilla_nombre:
        st.error("Este producto no tiene plantilla asignada en la columna «plantilla».")
    elif not ruta_plantilla:
        st.error(
            f"No se encuentra la plantilla «{plantilla_nombre}.docx». "
            f"Plantillas disponibles: {', '.join(plantillas_disponibles()) or 'ninguna'}."
        )
    else:
        st.caption(f"Plantilla: {os.path.basename(ruta_plantilla)} · Producto {estado}")

st.text_input("Nombre científico", value=nombre_cientifico, disabled=True)
if ingredientes:
    st.text_area("Ingredientes", value=ingredientes, disabled=True)

formas = opciones(df, "forma_capturado")
forma = st.radio("Método de producción", formas, horizontal=True)
de_cria = forma != SIN_SELECCION and es_de_cria(forma)

if de_cria:
    zona, arte = "", ""
    st.caption("Producto de cría: no se indican zona de captura ni arte de pesca.")
else:
    # En la columna de zonas hay también otros datos (nombres científicos): solo se ofrecen las zonas FAO
    zonas = [z for z in opciones(df, "zona_captura") if z == SIN_SELECCION or normalizar(z).startswith("FAO")]
    zona = st.selectbox("Zona de captura", zonas)
    arte = st.selectbox("Arte de pesca", opciones(df, "arte_pesca"))

pais = st.selectbox("País de origen", opciones(df, "pais_origen"))
lote = st.text_input("Lote").strip()

# Fechas según el estado del producto
fecha_descongelacion = None
fecha_congelacion = None
fecha_caducidad = None

if estado == "descongelado":
    fecha_descongelacion = st.date_input("Fecha de descongelación", value=date.today(), format="DD/MM/YYYY")
    fecha_caducidad = fecha_descongelacion + timedelta(days=DIAS_CADUCIDAD_DESCONGELADO)
    st.text_input(
        f"Fecha de caducidad (descongelación + {DIAS_CADUCIDAD_DESCONGELADO} días)",
        value=fecha_caducidad.strftime(FORMATO_FECHA),
        disabled=True,
    )
elif estado == "congelado":
    fecha_congelacion = st.date_input("Fecha de congelación", value=None, format="DD/MM/YYYY")
    fecha_caducidad = st.date_input("Fecha de caducidad", value=None, format="DD/MM/YYYY")
elif estado == "fresco":
    fecha_caducidad = st.date_input("Fecha de caducidad", value=None, format="DD/MM/YYYY")

# -----------------------------------------------------------------------------
# Generar
# -----------------------------------------------------------------------------
if st.button("✅ Generar etiqueta"):
    obligatorios = {
        "Producto": producto,
        "Método de producción": forma,
        "País de origen": pais,
        "Lote": lote,
        "Fecha de caducidad": fecha_caducidad,
    }
    if not de_cria:
        obligatorios["Zona de captura"] = zona
        obligatorios["Arte de pesca"] = arte
    if estado == "descongelado":
        obligatorios["Fecha de descongelación"] = fecha_descongelacion
    if estado == "congelado":
        obligatorios["Fecha de congelación"] = fecha_congelacion

    faltan = [k for k, v in obligatorios.items() if not v or v == SIN_SELECCION]
    if faltan:
        st.warning(f"Faltan campos obligatorios: {', '.join(faltan)}")
        st.stop()
    if not ruta_plantilla:
        st.error("No se puede generar: falta la plantilla de este producto.")
        st.stop()
    if fecha_congelacion and fecha_caducidad < fecha_congelacion:
        st.error("La fecha de caducidad no puede ser anterior a la de congelación.")
        st.stop()
    if fecha_caducidad < date.today():
        st.warning("Atención: la fecha de caducidad ya ha pasado.")

    campos = {
        "denominacion_comercial": producto,
        "nombre_cientifico": nombre_cientifico,
        "ingredientes": ingredientes,
        "forma_captura": forma,
        "metodo_produccion": "Acuicultura" if de_cria else "Pesca extractiva",
        "zona_captura": zona,
        "pais_origen": pais,
        "arte_pesca": arte,
        "lote": lote,
        "fecha_descongelacion": fecha_descongelacion.strftime(FORMATO_FECHA) if fecha_descongelacion else "",
        "fecha_congelacion": fecha_congelacion.strftime(FORMATO_FECHA) if fecha_congelacion else "",
        "fecha_caducidad": fecha_caducidad.strftime(FORMATO_FECHA) if fecha_caducidad else "",
    }

    try:
        doc = DocxTemplate(ruta_plantilla)
        doc.render(campos)
        salida = io.BytesIO()
        doc.save(salida)
    except Exception as e:
        st.error(f"No se pudo generar la etiqueta: {e}")
        st.stop()

    nombre_salida = f"ETIQUETA_{nombre_archivo_seguro(producto)}_{datetime.now():%Y%m%d_%H%M%S}.docx"
    st.success("Etiqueta generada. Revisa la etiqueta impresa antes de pegarla.")
    st.download_button(
        label="📥 Descargar etiqueta (Word)",
        data=salida.getvalue(),
        file_name=nombre_salida,
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    st.info("Si necesitas el archivo en PDF, abre el Word descargado y guárdalo como PDF.")
