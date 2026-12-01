"""
===============================================================================
SISTEMA DE GESTIÓN DE FINANZAS PERSONALES Y CONTROL QUINCENAL (FINSMART)
===============================================================================
Descripción:
    Aplicación web desarrollada en Streamlit para el control financiero 
    personalizado de flujos quincenales, portafolio de inversiones, presupuesto 
    basado en la regla 50/30/20 y administración de efectivo/billetera.

Arquitectura y Tecnologías:
    - Frontend / UI: Streamlit (con diseño responsivo en pestañas y gráficos interactivos Plotly).
    - Base de Datos: PostgreSQL hospedada en Neon (conexión mediante `psycopg2`).
    - Seguridad: Autenticación de usuarios con cifrado de contraseñas mediante `bcrypt` y `hashlib`.
    - Gestión de Fechas: Zona horaria explícita configurada para México (`America/Mexico_City`).

Estructura del Script:
    1. Configuración inicial y de zona horaria.
    2. Módulo de control de acceso y seguridad (Login / Registro).
    3. Barra lateral (Sidebar), privacidad y funciones de formato.
    4. Capa de abstracción de base de datos (CRUD de movimientos).
    5. Pestañas de la aplicación:
        - Tab 1: Resumen Ejecutivo (KPIs y distribución global).
        - Tab 2: Flujo Quincenal y Nómina (Registro, filtros por tipo y método de pago, edición).
        - Tab 3: Portafolio de Inversiones (CETES, Nu, Fintual, etc.).
        - Tab 4: Presupuesto Mensual (Regla 50/30/20).
        - Tab 5: Billetera y Efectivo (Control de bolsillo, retiros y gastos físicos).
===============================================================================
"""

import streamlit as st
import pandas as pd
import psycopg2
import bcrypt
import re
from datetime import datetime, date
from zoneinfo import ZoneInfo
import plotly.express as px
import hashlib

# =============================================================================
# CONFIGURACIÓN DE ZONA HORARIA LOCAL (MÉXICO)
# =============================================================================
TIMEZONE_MEXICO = ZoneInfo('America/Mexico_City')

def obtener_fecha_local():
    """Obtiene la fecha actual ajustada explícitamente a la zona horaria de Ciudad de México."""
    return datetime.now(TIMEZONE_MEXICO).date()

# =============================================================================
# 1. CONFIGURACIÓN INICIAL DE LA PÁGINA STREAMLIT
# =============================================================================
st.set_page_config(
    page_title="Finanzas Personales - Control Quincenal e Inversiones",
    page_icon="💰",
    layout="wide"
)

# =============================================================================
# 2. CONTROL DE ACCESO, AUTENTICACIÓN Y SEGURIDAD MULTIUSUARIO (BCRYPT)
# =============================================================================
def get_connection():
    """Establece y retorna una conexión activa a la base de datos PostgreSQL/Neon."""
    return psycopg2.connect(st.secrets["DATABASE_URL"])

def generar_hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def verificar_password(password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
        
    hashed_password = hashed_password.strip()
    
    if hashed_password.startswith("$2a$") or hashed_password.startswith("$2b$"):
        try:
            return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))
        except Exception:
            return False
            
    if len(hashed_password) == 64 and not hashed_password.startswith("$"):
        hash_ingresado = hashlib.sha256(password.encode('utf-8')).hexdigest()
        return hash_ingresado.lower() == hashed_password.lower()
            
    return password == hashed_password

def validar_usuario_db(username, password):
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, password_hash FROM usuarios WHERE LOWER(username) = %s",
                (username.lower().strip(),)
            )
            user = cur.fetchone()
            if user and verificar_password(password, user[2]):
                # Migración automática: si el hash guardado no es bcrypt (texto plano o SHA-256
                # heredado), se reemplaza por bcrypt en este inicio de sesión exitoso.
                hash_guardado = (user[2] or "").strip()
                if not (hash_guardado.startswith("$2a$") or hash_guardado.startswith("$2b$")):
                    cur.execute(
                        "UPDATE usuarios SET password_hash = %s WHERE id = %s",
                        (generar_hash_password(password), user[0])
                    )
                    conn.commit()
                return (user[0], user[1])
            return None
    except Exception as e:
        if conn: conn.rollback()
        st.error(f"Error en la autenticación: {e}")
        return None
    finally:
        if conn: conn.close()
            
def registrar_usuario_db(username, password, nombre):
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        
        cur.execute("SELECT id FROM usuarios WHERE LOWER(username) = %s;", (username.lower().strip(),))
        if cur.fetchone():
            return False, "El nombre de usuario ya existe. Intenta con otro."
        
        pass_hash = generar_hash_password(password)
        cur.execute(
            "INSERT INTO usuarios (username, nombre, password_hash) VALUES (%s, %s, %s);",
            (username.strip(), nombre.strip(), pass_hash)
        )
        conn.commit()
        cur.close()
        obtener_movimientos.clear()
        return True, "¡Cuenta creada con éxito! Ahora puedes iniciar sesión."
    except Exception as e:
        if conn: conn.rollback()
        return False, f"Error al registrar usuario: {e}"
    finally:
        if conn: conn.close()
            
def mostrar_login():
    st.markdown("""
        <style>
        .stApp {
            background: linear-gradient(135deg, #2b3a67 0%, #496a81 35%, #669bbc 70%, #8c7a6b 100%);
        }
        header {visibility: hidden;}

        .block-container {
            padding-top: 1rem !important;
            padding-bottom: 0rem !important;
        }

        div[data-testid="stForm"] {
            background: rgba(255, 255, 255, 0.22);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border-radius: 25px;
            border: 1px solid rgba(255, 255, 255, 0.3);
            box-shadow: 0 15px 35px rgba(0, 0, 0, 0.25);
            padding: 25px 30px 35px 30px;
            max-width: 440px;
            margin: auto;
        }

        div[data-testid="stForm"] label,
        div[data-testid="stForm"] label p {
            color: #ffffff !important;
            font-weight: 600 !important;
        }

        div[data-testid="stForm"] input {
            background-color: rgba(43, 67, 99, 0.65) !important;
            color: #ffffff !important;
            border: 1px solid rgba(255, 255, 255, 0.2) !important;
            border-radius: 8px !important;
        }
        
        div[data-testid="stForm"] input::placeholder {
            color: rgba(255, 255, 255, 0.6) !important;
        }

        div[data-testid="stForm"] button[type="submit"] {
            background: #ffffff !important;
            color: #2b3a67 !important;
            border: none !important;
            border-radius: 20px !important;
            padding: 10px 20px !important;
            font-weight: bold !important;
            width: 100% !important;
            box-shadow: 0 5px 15px rgba(0,0,0,0.2) !important;
            transition: all 0.3s ease !important;
            margin-top: 15px;
        }
        
        div[data-testid="stForm"] button[type="submit"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(0,0,0,0.3) !important;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 10px;
            justify-content: center;
        }
        .stTabs [data-baseweb="tab"] {
            color: white !important;
            font-weight: 600;
        }
        </style>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:
        col_img1, col_img2, col_img3 = st.columns([1, 2, 1])
        with col_img2:
            try: st.image("static/logo.png", use_container_width=True)
            except Exception: pass

        with st.form("form_auth"):
            st.markdown("<h2 style='text-align: center; color: white; margin-bottom: 10px; font-weight: 700;'>FINSMART</h2>", unsafe_allow_html=True)
            tab_log, tab_reg = st.tabs(["🔑 Iniciar Sesión", "📝 Crear Cuenta"])
            
            with tab_log:
                usuario_log = st.text_input("👤 Usuario", key="log_user", placeholder="Ingresa tu usuario")
                pass_log = st.text_input("🔒 Contraseña", type="password", key="log_pass", placeholder="Ingresa tu contraseña")
                submit_log = st.form_submit_button("LOGIN", use_container_width=True)
                
                if submit_log:
                    if not usuario_log or not pass_log:
                        st.warning("Completa todos los campos.")
                    else:
                        user_data = validar_usuario_db(usuario_log, pass_log)
                        if user_data:
                            st.session_state["autenticado"] = True
                            st.session_state["user_id"] = user_data[0]
                            st.session_state["username"] = user_data[1]
                            st.rerun()
                        else:
                            st.error("Usuario o contraseña incorrectos.")

            with tab_reg:
                nombre_reg = st.text_input("👤 Tu Nombre", key="reg_nombre", placeholder="Ej. Juan Pérez")
                usuario_reg = st.text_input("👤 Usuario", key="reg_user", placeholder="Crea un nombre de usuario")
                pass_reg1 = st.text_input("🔒 Contraseña", type="password", key="reg_pass1", placeholder="Mínimo 6 caracteres")
                pass_reg2 = st.text_input("🔒 Confirmar Contraseña", type="password", key="reg_pass2", placeholder="Repite tu contraseña")
                submit_reg = st.form_submit_button("CREAR CUENTA", use_container_width=True)
                
                if submit_reg:
                    if not nombre_reg or not usuario_reg or not pass_reg1 or not pass_reg2:
                        st.warning("Por favor completa todos los campos.")
                    elif pass_reg1 != pass_reg2:
                        st.error("Las contraseñas no coinciden.")
                    elif len(pass_reg1) < 6:
                        st.warning("La contraseña debe tener al menos 6 caracteres.")
                    else:
                        exito, msj = registrar_usuario_db(usuario_reg, pass_reg1, nombre_reg)
                        if exito: st.success(msj)
                        else: st.error(msj)

if "autenticado" not in st.session_state:
    st.session_state["autenticado"] = False

if not st.session_state["autenticado"]:
    mostrar_login()
    st.stop()

USER_ID = st.session_state.get("user_id")

if not USER_ID:
    st.warning("Sesión no válida. Por favor, vuelve a iniciar sesión.")
    st.stop()

# =============================================================================
# 3. SIDEBAR Y PRIVACIDAD
# =============================================================================
st.sidebar.title(f"👤 Dashboard — {st.session_state.get('username', 'Usuario')}")

ocultar_saldos = st.sidebar.toggle(
    "🙈 Modo Privacidad", 
    value=False, 
    help="Oculta los montos de ingresos, balance y saldos de pantalla."
)

if st.sidebar.button("Cerrar Sesión"):
    st.session_state["autenticado"] = False
    st.session_state.pop("user_id", None)
    st.session_state.pop("username", None)
    st.rerun()

def fmt_monto(valor):
    if ocultar_saldos:
        return "$ ••••••"
    return f"${valor:,.2f}"

# =============================================================================
# 4. CAPA DE BASE DE DATOS (CRUD MOVIMIENTOS)
# =============================================================================
@st.cache_data(ttl=60, show_spinner=False)
def obtener_movimientos(user_id):
    """Movimientos del usuario. Se guarda en caché 60 s para no consultar la BD
    una vez por pestaña; cualquier alta, edición o borrado limpia la caché."""
    conn = None
    try:
        conn = get_connection()
        query = """
            SELECT id, fecha, tipo, categoria, monto, descripcion 
            FROM movimientos 
            WHERE user_id = %s 
            ORDER BY fecha DESC, id DESC
        """
        return pd.read_sql_query(query, conn, params=(user_id,))
    except Exception as e:
        st.error(f"Error al consultar la base de datos: {e}")
        return pd.DataFrame()
    finally:
        if conn: conn.close()

def guardar_movimiento(tipo, monto, categoria, descripcion, fecha, user_id):
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO movimientos (tipo, monto, categoria, descripcion, fecha, user_id) VALUES (%s, %s, %s, %s, %s, %s)",
            (tipo, monto, categoria, descripcion.strip(), fecha, user_id)
        )
        conn.commit()
        cur.close()
        obtener_movimientos.clear()
        return True
    except Exception as e:
        if conn: conn.rollback()
        st.error(f"Error al guardar: {e}")
        return False
    finally:
        if conn: conn.close()

def eliminar_movimiento(id_mov, user_id):
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM movimientos WHERE id = %s AND user_id = %s;",
                (id_mov, user_id)
            )
            conn.commit()
            obtener_movimientos.clear()
            return True
    except Exception as e:
        if conn:
            conn.rollback()
        st.error(f"Error al eliminar el registro: {e}")
        return False
    finally:
        if conn:
            conn.close()

def actualizar_movimiento(id_movimiento, tipo, monto, categoria, descripcion, fecha, user_id):
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        query = """
            UPDATE movimientos 
            SET tipo = %s, monto = %s, categoria = %s, descripcion = %s, fecha = %s, user_id = %s
            WHERE id = %s AND user_id = %s
        """
        cur.execute(query, (tipo, monto, categoria, descripcion, fecha, user_id, id_movimiento, user_id))
        conn.commit()
        cur.close()
        obtener_movimientos.clear()
        return True
    except Exception as e:
        if conn: conn.rollback()
        st.error(f"Error al actualizar: {e}")
        return False
    finally:
        if conn: conn.close()

actualizar_movimiento_db = actualizar_movimiento

# =============================================================================
# 4.1 CATÁLOGOS Y REGLAS DE NEGOCIO COMPARTIDAS
# =============================================================================
# Una sola fuente de verdad para categorías: se usa al registrar y al editar,
# así ya no se cuelan variantes como "Alimentacion" u "Otro Egreso".
CATEGORIAS = {
    "Ingreso": ["Nómina / Sueldo Quincenal", "Retiro de Inversión a Débito", "Ventas / Ingresos Extra",
                "Otros Ingresos", "Ajuste de Efectivo"],
    "Retiro": ["Retiro de Cajero (Débito ➔ Efectivo)", "Traspaso entre Cuentas"],
    "Egreso": ["Pago TDC (Tarjeta de Crédito)", "Aportación a Inversión (Enviado a CETES/Fintual)",
               "Alimentación / Súper", "Vivienda / Servicios", "Transporte / Gasolina",
               "Salud / Gastos Médicos", "Ocio / Entretenimiento", "Suscripciones", "Otros Egresos"],
}
TIPOS_MOVIMIENTO = ["Egreso", "Ingreso", "Retiro", "Inversion"]
PREFIJO_EFECTIVO = "[💵 Efectivo]"


def opciones_categoria(tipo, categoria_actual=None):
    """Categorías válidas para un tipo. Si el registro trae una categoría vieja que ya no
    existe en el catálogo, se muestra al final para poder corregirla."""
    if tipo == "Inversion":
        opciones = [f"Inversión - {p}" for p in PLATAFORMAS_INVERSION]
    else:
        opciones = list(CATEGORIAS.get(tipo, CATEGORIAS["Egreso"]))
    if categoria_actual and categoria_actual not in opciones:
        opciones.append(categoria_actual)
    return opciones


def mask_es_inversion(df):
    """Fotos de saldo / movimientos del portafolio. Solo el tipo 'Inversion' cuenta:
    un Egreso 'Aportación a Inversión' es dinero que SALE del débito y debe restarse del flujo."""
    return df['tipo'].astype(str).str.lower().eq('inversion')


def mask_es_efectivo(df):
    """Movimientos pagados en efectivo: la app siempre antepone '[💵 Efectivo]' a la descripción."""
    return df['descripcion'].astype(str).str.startswith(PREFIJO_EFECTIVO)


def calcular_saldo_debito(df_flujo):
    """Saldo en la tarjeta de débito con una sola regla para toda la app:
    ingresos − egresos pagados con débito − retiros de cajero.
    Es la misma regla con la que el usuario cuadra contra su banco (las diferencias
    las corrige registrando un egreso 'Ajuste'), por eso incluye todos los ingresos."""
    if df_flujo.empty:
        return 0.0
    ingresos_banco = df_flujo[df_flujo['tipo'] == 'Ingreso']['monto'].sum()
    egresos_debito = df_flujo[(df_flujo['tipo'] == 'Egreso') & ~mask_es_efectivo(df_flujo)]['monto'].sum()
    retiros = df_flujo[df_flujo['tipo'] == 'Retiro']['monto'].sum()
    return float(ingresos_banco - egresos_debito - retiros)


PLATAFORMAS_INVERSION = ["Nu (Cajita)", "CETES Directo", "Finsus", "Fintual", "Mercado Pago / Fondo",
                         "GBM / Acciones", "Fondo de Emergencia", "Otra Plataforma"]


def calcular_portafolio(df_raw):
    """Saldo actual por plataforma recorriendo su historial en orden:
    'Actualización de Saldo Total' reemplaza el saldo, 'Aportación Directa' suma y
    'Retiro Parcial/Total' resta. La tasa es la última distinta de cero registrada."""
    columnas = ["Plataforma", "Saldo Actual", "Tasa Anual (%)", "Ganancia Est. / Mes", "Última Fecha"]
    df_inv = df_raw[mask_es_inversion(df_raw)].copy()
    if df_inv.empty:
        return pd.DataFrame(columns=columnas)

    df_inv['fecha_dt'] = pd.to_datetime(df_inv['fecha'])
    df_inv['Plataforma'] = (df_inv['categoria'].astype(str)
                            .str.replace("Inversión - ", "", regex=False)
                            .str.replace("Inversion - ", "", regex=False).str.strip())
    df_inv['tasa'] = pd.to_numeric(df_inv['descripcion'].astype(str).str.extract(r"Tasa:\s*([\d\.]+)%")[0], errors='coerce').fillna(0.0)
    df_inv = df_inv.sort_values(by=['Plataforma', 'fecha_dt', 'id'])

    filas = []
    for plat, grupo in df_inv.groupby('Plataforma'):
        saldo, tasa = 0.0, 0.0
        for _, reg in grupo.iterrows():
            desc = str(reg['descripcion'])
            monto = float(reg['monto'])
            if "Aportación Directa" in desc:
                saldo += monto
            elif "Retiro Parcial/Total" in desc:
                saldo = max(0.0, saldo - monto)
            else:
                saldo = monto
            if reg['tasa'] > 0:
                tasa = float(reg['tasa'])
        filas.append({
            "Plataforma": plat,
            "Saldo Actual": saldo,
            "Tasa Anual (%)": tasa,
            "Ganancia Est. / Mes": saldo * (tasa / 100) / 12,
            "Última Fecha": grupo['fecha_dt'].max().date(),
        })
    return pd.DataFrame(filas, columns=columnas)

# =============================================================================
# 5. ESTRUCTURA PRINCIPAL DEL DASHBOARD (PESTAÑAS)
# =============================================================================
st.title("💰 Control de Finanzas e Inversiones")

tab_kpis, tab_flujo, tab_ahorros, tab_presupuesto, tab_efectivo = st.tabs([
    "🎯 Resumen Ejecutivo (KPIs)",
    "💵 Flujo Quincenal y Nómina", 
    "📈 Portafolio de Inversiones",
    "📊 Presupuesto Mensual (50/30/20)",
    "👛 Billetera y Efectivo"
])

# =============================================================================
# PESTAÑA 1: RESUMEN EJECUTIVO (KPIS)
# =============================================================================
with tab_kpis:
    st.markdown("### 🎯 Visión General de Salud Financiera")
    st.caption("Resumen consolidado en tiempo real: patrimonio actual, disponible del ciclo e historial acumulado.")

    df_raw_kpi = obtener_movimientos(USER_ID)

    if not df_raw_kpi.empty:
        df_raw_kpi['fecha_dt'] = pd.to_datetime(df_raw_kpi['fecha'])
        
        # --- PORTAFOLIO (aportaciones suman, retiros restan, actualizaciones reemplazan) ---
        mask_inv = mask_es_inversion(df_raw_kpi)
        df_portafolio_kpi = calcular_portafolio(df_raw_kpi)
        total_inversiones = float(df_portafolio_kpi['Saldo Actual'].sum()) if not df_portafolio_kpi.empty else 0.0
        rendimiento_mensual_est = float(df_portafolio_kpi['Ganancia Est. / Mes'].sum()) if not df_portafolio_kpi.empty else 0.0

        df_flujo_kpi = df_raw_kpi[~mask_inv].copy()
        es_efectivo_kpi = mask_es_efectivo(df_flujo_kpi)

        # --- CÁLCULOS HISTÓRICOS ---
        mask_nomina_hist = (df_flujo_kpi['tipo'] == 'Ingreso') & (df_flujo_kpi['categoria'].str.contains("Nómina", case=False, na=False))
        total_nomina_historica = df_flujo_kpi[mask_nomina_hist]['monto'].sum()

        gastos_debito_historicos = df_flujo_kpi[(df_flujo_kpi['tipo'] == 'Egreso') & ~es_efectivo_kpi]['monto'].sum()
        gastos_efectivo_historicos = df_flujo_kpi[(df_flujo_kpi['tipo'] == 'Egreso') & es_efectivo_kpi]['monto'].sum()
        total_gastos_historicos = gastos_debito_historicos + gastos_efectivo_historicos

        saldo_debito = calcular_saldo_debito(df_flujo_kpi)

        mask_entradas_ef = (df_flujo_kpi['tipo'] == 'Retiro') | (df_flujo_kpi['categoria'] == 'Ajuste de Efectivo')
        tot_retirado = df_flujo_kpi[mask_entradas_ef]['monto'].sum()
        saldo_efectivo = tot_retirado - gastos_efectivo_historicos

        liquidez_inmediata = saldo_debito + saldo_efectivo
        patrimonio_neto = liquidez_inmediata + total_inversiones

        # --- CÁLCULOS DEL CICLO DE NÓMINA ---
        hoy = pd.Timestamp(obtener_fecha_local())
        df_nominas_kpi = df_flujo_kpi[mask_nomina_hist].sort_values('fecha_dt', ascending=False)

        if not df_nominas_kpi.empty:
            ult_nom = df_nominas_kpi.iloc[0]
            ini_q = pd.Timestamp(ult_nom['fecha_dt'])
            monto_nom = float(ult_nom['monto'])
            # Remanente = saldo en débito al cierre del ciclo anterior, con la misma regla que el saldo actual.
            remanente_anterior = max(0.0, calcular_saldo_debito(df_flujo_kpi[df_flujo_kpi['fecha_dt'] < ini_q.normalize()]))
        else:
            ini_q = hoy.replace(day=1)
            monto_nom = 0.0
            remanente_anterior = 0.0

        disponible_total_ciclo = monto_nom + remanente_anterior

        df_ciclo_actual = df_flujo_kpi[df_flujo_kpi['fecha_dt'] >= ini_q.normalize()]
        es_efectivo_ciclo = mask_es_efectivo(df_ciclo_actual)
        gastos_debito_ciclo = df_ciclo_actual[(df_ciclo_actual['tipo'] == 'Egreso') & ~es_efectivo_ciclo]['monto'].sum()
        gastos_efectivo_ciclo = df_ciclo_actual[(df_ciclo_actual['tipo'] == 'Egreso') & es_efectivo_ciclo]['monto'].sum()
        total_gastado_ciclo = gastos_debito_ciclo + gastos_efectivo_ciclo

        pct_real_gastado = (total_gastado_ciclo / disponible_total_ciclo * 100) if disponible_total_ciclo > 0 else 0.0

        # --- DESPLIEGUE VISUAL KPI ---
        st.markdown("#### 🏦 Balance Actual")
        kpi1, kpi2, kpi3, kpi4 = st.columns(4)
        kpi1.metric("🌐 Patrimonio Neto Total", fmt_monto(patrimonio_neto))
        kpi2.metric("💧 Liquidez Inmediata", fmt_monto(liquidez_inmediata))
        kpi3.metric("📈 Capital Invertido", fmt_monto(total_inversiones))
        kpi4.metric("💰 Rendimiento Pasivo Est.", fmt_monto(rendimiento_mensual_est), delta=f"+${rendimiento_mensual_est*12:,.2f}/año")

        st.markdown("---")

        st.markdown(f"#### 💳 Ciclo de Nómina Activo *(Desde {ini_q.strftime('%d/%m/%Y')})*")
        cg1, cg2, cg3, cg4 = st.columns(4)
        
        with cg1:
            st.metric("💰 Disponible Total Ciclo", fmt_monto(disponible_total_ciclo))
            st.caption(f"🟢 **Nómina:** {fmt_monto(monto_nom)} | **Remanente:** {fmt_monto(remanente_anterior)}")
        
        cg2.metric("💳 Gastado Débito (Ciclo)", fmt_monto(gastos_debito_ciclo), delta_color="inverse")
        cg3.metric("👛 Gastado Efectivo (Ciclo)", fmt_monto(gastos_efectivo_ciclo), delta_color="inverse")
        
        pct_saldo_debito = (saldo_debito / disponible_total_ciclo * 100) if disponible_total_ciclo > 0 else 0.0
        cg4.metric("💵 Saldo Disponible en Débito", fmt_monto(saldo_debito), delta=f"{pct_saldo_debito:.1f}% disponible en banco")

        st.markdown("---")

        st.markdown("#### 📜 Acumulado Histórico")
        ch1, ch2, ch3, ch4 = st.columns(4)
        ch1.metric("💼 Total Nómina Ingresada", fmt_monto(total_nomina_historica))
        ch2.metric("💳 Total Gastado en Débito", fmt_monto(gastos_debito_historicos))
        ch3.metric("👛 Total Gastado en Efectivo", fmt_monto(gastos_efectivo_historicos))
        ch4.metric("💸 Total Gastos Históricos", fmt_monto(total_gastos_historicos))

        st.markdown("---")

        # =========================================================
        # GRÁFICA CORREGIDA: DESTINO DE LA NÓMINA CON SALDO REAL
        # =========================================================
        st.markdown("#### 🍩 Destino y Composición de la Nómina del Ciclo")
        st.caption("Filtra por periodo para analizar la distribución de tus egresos alineada con tu saldo bancario real.")

        col_f1, col_f2 = st.columns([1, 2])
        with col_f1:
            fecha_inicio_default = ini_q.date()
            fecha_fin_default = hoy.date()
            
            rango_fechas = st.date_input(
                "📅 Selecciona el rango de fechas:",
                value=(fecha_inicio_default, fecha_fin_default),
                key="filtro_fechas_grafica_destino"
            )

        if isinstance(rango_fechas, tuple) and len(rango_fechas) == 2:
            f_inicio, f_fin = rango_fechas
        else:
            f_inicio, f_fin = fecha_inicio_default, fecha_fin_default

        # Filtrado de egresos por rango de fechas seleccionado
        mask_fechas = (
            (df_flujo_kpi['fecha_dt'].dt.date >= f_inicio) & 
            (df_flujo_kpi['fecha_dt'].dt.date <= f_fin)
        )
        df_filtrado_grafica = df_flujo_kpi[mask_fechas].copy()

        # 1. Identificar Pagos a TDC
        mask_tdc_filtrado = (
            (df_filtrado_grafica['tipo'] == 'Egreso') & 
            (
                df_filtrado_grafica['categoria'].str.contains("TDC|Tarjeta de Crédito|Credito", case=False, na=False) |
                df_filtrado_grafica['descripcion'].str.contains("TDC|Tarjeta de Crédito|Credito", case=False, na=False)
            )
        )
        pagos_tdc_filtrado = df_filtrado_grafica[mask_tdc_filtrado]['monto'].sum()

        # 2. Identificar Gastos en Débito Puros (excluyendo TDC)
        mask_debito_filtrado = (df_filtrado_grafica['tipo'] == 'Egreso') & (~mask_es_efectivo(df_filtrado_grafica))
        gastos_debito_totales = df_filtrado_grafica[mask_debito_filtrado]['monto'].sum()
        gastos_debito_puros = max(0.0, gastos_debito_totales - pagos_tdc_filtrado)

        # 3. Identificar Gastos en Efectivo
        mask_efectivo_filtrado = (df_filtrado_grafica['tipo'] == 'Egreso') & (mask_es_efectivo(df_filtrado_grafica))
        gastos_efectivo_filtrado = df_filtrado_grafica[mask_efectivo_filtrado]['monto'].sum()

        # 4. SALDO LIBRE VINCULADO AL BANCO REAL (Sincronizado con Saldo Disponible en Débito)
        saldo_libre_filtrado = max(0.0, saldo_debito)

        # 5. BASE DE GRÁFICA REAL
        base_disponible_periodo = saldo_libre_filtrado + pagos_tdc_filtrado + gastos_debito_puros + gastos_efectivo_filtrado

        df_destino_nomina = pd.DataFrame({
            "Destino": [
                "💳 Pagos a TDC", 
                "🔵 Gastos en Débito", 
                "👛 Gastos en Efectivo", 
                "🟢 Saldo Libre / Disponible"
            ],
            "Monto": [
                pagos_tdc_filtrado, 
                gastos_debito_puros, 
                gastos_efectivo_filtrado, 
                saldo_libre_filtrado
            ]
        })

        df_destino_nomina = df_destino_nomina[df_destino_nomina["Monto"] > 0]

        if not df_destino_nomina.empty:
            fig_destino = px.pie(
                df_destino_nomina, 
                values="Monto", 
                names="Destino", 
                hole=0.50,
                color="Destino",
                color_discrete_map={
                    "💳 Pagos a TDC": "#EF4444",
                    "🔵 Gastos en Débito": "#3B82F6",
                    "👛 Gastos en Efectivo": "#F59E0B",
                    "🟢 Saldo Libre / Disponible": "#60A5FA"
                }
            )
            
            fig_destino.update_traces(
                textposition='auto', 
                textinfo='percent+label',
                hovertemplate='<b>%{label}</b><br>Monto: $%{value:,.2f}<br>Porcentaje: %{percent}'
            )
            
            fig_destino.update_layout(
                annotations=[dict(
                    text=f"<b>Total Evaluado</b><br>{fmt_monto(base_disponible_periodo)}", 
                    x=0.5, y=0.5, 
                    font_size=15, 
                    showarrow=False
                )],
                height=500, 
                showlegend=True,
                legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5),
                margin=dict(t=20, b=40, l=10, r=10)
            )
            
            st.plotly_chart(fig_destino, use_container_width=True)

            # Tarjetas de métricas numéricas inferiores
            col_m1, col_m2, col_m3, col_m4 = st.columns(4)
            col_m1.metric("💳 Pagos a TDC", fmt_monto(pagos_tdc_filtrado))
            col_m2.metric("🔵 Gastos en Débito", fmt_monto(gastos_debito_puros))
            col_m3.metric("👛 Gastos en Efectivo", fmt_monto(gastos_efectivo_filtrado))
            col_m4.metric("🟢 Saldo Libre", fmt_monto(saldo_libre_filtrado), help="Cuadra 100% con tu Saldo Disponible en Débito")

# =============================================================================
# PESTAÑA 2: FLUJO QUINCENAL Y NÓMINA (RESTAURADA CON GRÁFICA Y CONTROL DE DÍAS)
# =============================================================================
with tab_flujo:
    
    with st.expander("➕ Registrar Movimiento de Nómina, Gastos o Retiros", expanded=False):
        tipo = st.selectbox("Tipo de Movimiento", ["Egreso", "Ingreso", "Retiro"], key="selector_tipo_movimiento")
        
        # "Ajuste de Efectivo" se registra desde la pestaña Billetera, no aquí.
        categorias_dinamicas = [c for c in CATEGORIAS[tipo] if c != "Ajuste de Efectivo"]

        with st.form("form_finanzas", clear_on_submit=True):
            col1, col2, col3 = st.columns(3)
            with col1:
                monto = st.number_input("Monto ($)", min_value=0.01, step=50.0, format="%.2f")
                metodo_pago = st.selectbox("Forma de Pago / Origen", ["💳 Tarjeta de Débito (Nómina)", "💵 Efectivo"])
            with col2:
                categoria = st.selectbox("Categoría", categorias_dinamicas)
                fecha = st.date_input("Fecha de Operación", obtener_fecha_local(), key="fecha_flujo")
            with col3:
                descripcion_user = st.text_input("Descripción / Detalle", placeholder="Ej. Depósito nómina, Súper, etc.", max_chars=120)
                submit = st.form_submit_button("💾 Guardar Registro", use_container_width=True)

            if submit:
                desc_final = f"[{metodo_pago}] {descripcion_user}".strip()
                if guardar_movimiento(tipo, monto, categoria, desc_final, fecha, USER_ID):
                    st.success(f"✅ {tipo} ({categoria}) registrado con éxito.")
                    st.rerun()

    st.markdown("---")

    df_raw = obtener_movimientos(USER_ID)

    if not df_raw.empty:
        mask_inversion = mask_es_inversion(df_raw)
        
        df_flujo = df_raw[~mask_inversion].copy()
        
        if not df_flujo.empty:
            df_flujo['fecha'] = pd.to_datetime(df_flujo['fecha'])
            fecha_local_actual = obtener_fecha_local()
            hoy_ts = pd.Timestamp(fecha_local_actual)
            hoy_date = fecha_local_actual

            st.markdown("### 📅 Ciclo de Nómina Actual")
            
            df_nominas = df_flujo[
                (df_flujo['tipo'] == 'Ingreso') & 
                (df_flujo['categoria'].str.contains("Nómina", case=False, na=False))
            ].sort_values('fecha', ascending=False)

            if not df_nominas.empty:
                ultima_nomina = df_nominas.iloc[0]
                inicio_q = pd.Timestamp(ultima_nomina['fecha'])
                nomina_ingresada_ciclo = float(ultima_nomina['monto'])
            else:
                inicio_q = hoy_ts.replace(day=1)
                nomina_ingresada_ciclo = 0.0

            fin_q = hoy_ts 
            df_q_actual = df_flujo[(df_flujo['fecha'] >= inicio_q.normalize()) & (df_flujo['fecha'] <= fin_q.normalize())]
            
            nomina_restante = calcular_saldo_debito(df_flujo)

            mask_debito_q = ~mask_es_efectivo(df_q_actual)
            gastos_debito_ciclo = df_q_actual[(df_q_actual['tipo'] == 'Egreso') & mask_debito_q]['monto'].sum()
            gastos_efectivo_ciclo = df_q_actual[(df_q_actual['tipo'] == 'Egreso') & mask_es_efectivo(df_q_actual)]['monto'].sum()

            col_q1, col_q2, col_q3, col_q4 = st.columns(4)
            col_q1.metric("💵 Saldo Real en Débito (Acumulado)", fmt_monto(nomina_restante))
            col_q2.metric("💳 Gastos con Débito (Ciclo)", fmt_monto(gastos_debito_ciclo), delta_color="inverse")
            col_q3.metric("💵 Gastos en Efectivo (Ciclo)", fmt_monto(gastos_efectivo_ciclo), delta_color="inverse")
            col_q4.metric("🏦 Nómina Recibida", fmt_monto(nomina_ingresada_ciclo))

            # --- SECCIÓN RESTAURADA: GRÁFICO DE BARRAS POR CATEGORÍA Y RITMO DIARIO ---
            st.markdown("---")
            col_graf_flujo1, col_graf_flujo2 = st.columns([1, 1])

            with col_graf_flujo1:
                st.markdown("#### 🛒 Desglose de Gastos por Categoría")
                df_egresos = df_flujo[(df_flujo['tipo'] == 'Egreso')]
                if not df_egresos.empty:
                    gastos_cat = df_egresos.groupby('categoria')['monto'].sum().reset_index()
                    fig_cat = px.bar(
                        gastos_cat, x='monto', y='categoria', orientation='h',
                        color='monto', color_continuous_scale='Reds',
                        text_auto='.2f', labels={'monto': 'Total ($)', 'categoria': 'Categoría'}
                    )
                    fig_cat.update_layout(showlegend=False, coloraxis_showscale=False, margin=dict(t=10, b=10, l=10, r=10))
                    st.plotly_chart(fig_cat, use_container_width=True)
                else:
                    st.info("No hay egresos registrados para graficar.")

            with col_graf_flujo2:
                st.markdown("#### 🚨 Control y Ritmo de Gasto")
                dia_pago = inicio_q.day
                if dia_pago >= 25 or dia_pago <= 5:
                    if inicio_q.day >= 25:
                        mes_target = inicio_q.month + 1 if inicio_q.month < 12 else 1
                        anio_target = inicio_q.year if inicio_q.month < 12 else inicio_q.year + 1
                        fecha_estimada_fin = pd.Timestamp(year=anio_target, month=mes_target, day=15)
                    else:
                        fecha_estimada_fin = inicio_q.replace(day=15)
                else:
                    proximo_mes = (inicio_q.replace(day=28) + pd.Timedelta(days=4))
                    fecha_estimada_fin = proximo_mes.replace(day=1) - pd.Timedelta(days=1)

                dias_restantes = max((fecha_estimada_fin.date() - hoy_date).days + 1, 1)
                gasto_diario_sugerido = nomina_restante / dias_restantes if nomina_restante > 0 else 0.00

                st.metric("⏳ Días Est. para Próximo Pago", f"{dias_restantes} días", delta=f"Proyectado al {fecha_estimada_fin.strftime('%d/%m')}")
                st.metric("💳 Gasto Diario Máximo Sugerido", fmt_monto(gasto_diario_sugerido))

            st.markdown("---")

            # --- TABLA DE HISTORIAL Y FILTROS ---
            st.markdown("### 📋 Historial Completo de Nómina y Gastos")
            df_display = df_flujo.copy()
            df_display['fecha_str'] = df_display['fecha'].dt.strftime('%Y-%m-%d')
            
            with st.expander("🔍 Filtros de Búsqueda Avanzada", expanded=False):
                col_f_flujo1, col_f_flujo2, col_f_flujo3, col_f_flujo4 = st.columns(4)
                
                with col_f_flujo1:
                    min_fecha_f = df_display['fecha'].min().date()
                    max_fecha_f = df_display['fecha'].max().date()
                    f_rango = st.date_input("Rango de Fechas", [min_fecha_f, max_fecha_f], key="f_rango_flujo")
                    
                with col_f_flujo2:
                    tipos_disponibles = ["Todos"] + list(df_display['tipo'].unique())
                    f_tipo = st.selectbox("Tipo de Movimiento", tipos_disponibles, key="f_tipo_flujo")
                    
                with col_f_flujo3:
                    f_metodo = st.selectbox(
                        "💳 Método de Pago", 
                        ["Todos", "Tarjeta de Débito", "Efectivo"], 
                        key="f_metodo_pago"
                    )
                    
                with col_f_flujo4:
                    f_texto = st.text_input("Buscar Descripción / Categoría", "", key="f_texto_flujo")

            if isinstance(f_rango, (list, tuple)) and len(f_rango) == 2:
                df_display = df_display[(df_display['fecha'].dt.date >= f_rango[0]) & (df_display['fecha'].dt.date <= f_rango[1])]
            
            if f_tipo != "Todos":
                df_display = df_display[df_display['tipo'] == f_tipo]
                
            if f_metodo != "Todos":
                if f_metodo == "Tarjeta de Débito":
                    df_display = df_display[~mask_es_efectivo(df_display)]
                elif f_metodo == "Efectivo":
                    df_display = df_display[mask_es_efectivo(df_display)]

            if f_texto:
                df_display = df_display[
                    df_display['descripcion'].str.contains(f_texto, case=False, na=False) |
                    df_display['categoria'].str.contains(f_texto, case=False, na=False)
                ]

            config_columnas = {
                "id": st.column_config.NumberColumn("ID", format="%d"),
                "fecha_str": "Fecha",
                "tipo": "Tipo",
                "categoria": "Categoría",
                "monto": st.column_config.NumberColumn("Monto", format="$%.2f"),
                "descripcion": "Descripción"
            }

            if ocultar_saldos:
                df_display_show = df_display.copy()
                df_display_show['monto'] = "••••••"
                st.dataframe(df_display_show[['id', 'fecha_str', 'tipo', 'categoria', 'monto', 'descripcion']], column_config=config_columnas, use_container_width=True, hide_index=True)
            else:
                st.dataframe(df_display[['id', 'fecha_str', 'tipo', 'categoria', 'monto', 'descripcion']], column_config=config_columnas, use_container_width=True, hide_index=True)

            with st.expander("✏️ Editar o Eliminar un Registro"):
                opciones_registros = {
                    f"ID {row['id']} | {row['fecha_str']} - {row['descripcion']} (${row['monto']:,.2f})": row['id']
                    for _, row in df_display.iterrows()
                }
                if opciones_registros:
                    registro_sel = st.selectbox("Selecciona registro:", list(opciones_registros.keys()))
                    id_seleccionado = opciones_registros[registro_sel]
                    datos_reg = df_display[df_display['id'] == id_seleccionado].iloc[0]
                    
                    col_edit1, col_edit2 = st.columns(2)
                    with col_edit1:
                        st.markdown("#### 🔄 Editar")
                        # El tipo va fuera del formulario para que la lista de categorías se actualice al cambiarlo.
                        # Arranca en el tipo actual del registro (antes siempre arrancaba en "Egreso").
                        tipo_actual = str(datos_reg['tipo'])
                        e_tipo = st.selectbox(
                            "Tipo", TIPOS_MOVIMIENTO,
                            index=TIPOS_MOVIMIENTO.index(tipo_actual) if tipo_actual in TIPOS_MOVIMIENTO else 0,
                            key=f"e_tipo_flujo_{id_seleccionado}"
                        )
                        cats_edit = opciones_categoria(e_tipo, str(datos_reg['categoria']) if e_tipo == tipo_actual else None)
                        with st.form("form_editar_flujo"):
                            e_fecha = st.date_input("Fecha Correcta", datos_reg['fecha'].date())
                            e_monto = st.number_input("Monto ($)", value=float(datos_reg['monto']), min_value=0.01, step=10.0, format="%.2f")
                            e_cat = st.selectbox(
                                "Categoría", cats_edit,
                                index=cats_edit.index(datos_reg['categoria']) if datos_reg['categoria'] in cats_edit else 0
                            )
                            e_desc = st.text_input("Descripción", value=datos_reg['descripcion'])
                            
                            btn_actualizar = st.form_submit_button("💾 Guardar Cambios")
                            if btn_actualizar:
                                if actualizar_movimiento(id_seleccionado, e_tipo, e_monto, e_cat, e_desc, e_fecha, USER_ID):
                                    st.success("✅ Registro actualizado.")
                                    st.rerun()

                    with col_edit2:
                        st.markdown("#### 🗑️ Eliminar")
                        confirmar_borrado = st.checkbox("Confirmo que quiero borrar este registro", key=f"conf_del_flujo_{id_seleccionado}")
                        if st.button("❌ Borrar Registro", use_container_width=True, disabled=not confirmar_borrado):
                            if eliminar_movimiento(id_seleccionado, USER_ID):
                                st.success("✅ Registro eliminado.")
                                st.rerun()
        else:
            st.info("Aún no tienes movimientos registrados.")
    else:
        st.info("Aún no hay registros en la base de datos.")

# =============================================================================
# PESTAÑA 3: PORTAFOLIO DE INVERSIONES
# =============================================================================
with tab_ahorros:
    st.markdown("### 📈 Portafolio de Inversiones (CETES, Fintual, Nu)")
    current_user_id = st.session_state.get("user_id")

    with st.expander("➕ Registrar / Actualizar Saldo de Inversión", expanded=False):
        with st.form("form_inversiones", clear_on_submit=True):
            col_inv1, col_inv2, col_inv3 = st.columns(3)
            with col_inv1:
                plataforma = st.selectbox("Plataforma / Fondo", PLATAFORMAS_INVERSION)
                monto_inv = st.number_input("Monto ($)", min_value=1.0, step=100.0, format="%.2f",
                                            help="Actualización: saldo total que ves en la app. Aportación: lo que depositaste. Retiro: lo que sacaste.")
                tasa_anual_inv = st.number_input("Tasa Anual (%)", min_value=0.0, max_value=100.0, value=0.0, step=0.1, format="%.2f")
            with col_inv2:
                tipo_operacion = st.selectbox("Tipo de Movimiento", ["Actualización de Saldo Total", "Aportación Directa", "Retiro Parcial/Total"])
                fecha_inv = st.date_input("Fecha", obtener_fecha_local(), key="fecha_inv")
            with col_inv3:
                notas_inv = st.text_input("Notas / Detalle", placeholder="Ej. Saldo al revisar la app hoy")
                submit_inv = st.form_submit_button("💾 Guardar Inversión", use_container_width=True)

            if submit_inv and tasa_anual_inv <= 0:
                st.error("Indica la tasa anual de la plataforma (mayor a 0%). Si no la sabes, revisa la app de la plataforma.")
            elif submit_inv:
                desc_completa = f"[{plataforma} | Tasa: {tasa_anual_inv:.2f}%] {tipo_operacion}: {notas_inv}".strip()
                categoria_inv = f"Inversión - {plataforma}"
                
                if guardar_movimiento("Inversion", monto_inv, categoria_inv, desc_completa, fecha_inv, current_user_id):
                    st.success(f"✅ Portafolio de {plataforma} actualizado.")
                    st.rerun()

    st.markdown("---")

    df_raw = obtener_movimientos(current_user_id)
    
    if not df_raw.empty:
        df_resumen_inv = calcular_portafolio(df_raw)

        if not df_resumen_inv.empty:
            # Aviso de saldos viejos: un portafolio sin actualizar distorsiona el patrimonio neto.
            hoy_inv = obtener_fecha_local()
            for _, fila in df_resumen_inv.iterrows():
                dias = (hoy_inv - fila['Última Fecha']).days
                if dias > 30:
                    st.warning(f"⏰ {fila['Plataforma']}: tu último saldo registrado tiene {dias} días. Actualízalo para que tu patrimonio sea real.")

            st.dataframe(
                df_resumen_inv,
                column_config={
                    "Plataforma": "Fondo / Plataforma",
                    "Saldo Actual": st.column_config.NumberColumn("Saldo Actual", format="$%.2f"),
                    "Tasa Anual (%)": st.column_config.NumberColumn("Tasa Anual", format="%.2f%%"),
                    "Ganancia Est. / Mes": st.column_config.NumberColumn("Est. Ganancia/Mes", format="$%.2f"),
                    "Última Fecha": st.column_config.DateColumn("Último Registro", format="DD/MM/YYYY")
                },
                use_container_width=True,
                hide_index=True
            )

            st.markdown("---")
            col_graf_inv1, col_graf_inv2 = st.columns(2)

            with col_graf_inv1:
                st.markdown("#### 🥧 Distribución del Portafolio")
                fig_pie_inv = px.pie(
                    df_resumen_inv, values='Saldo Actual', names='Plataforma', hole=0.4,
                    color_discrete_sequence=px.colors.qualitative.Bold
                )
                fig_pie_inv.update_traces(textinfo='percent+label')
                fig_pie_inv.update_layout(showlegend=False, margin=dict(t=10, b=10, l=10, r=10))
                st.plotly_chart(fig_pie_inv, use_container_width=True)

            with col_graf_inv2:
                st.markdown("#### 💸 Rendimiento Estimado por Fondo ($/Mes)")
                fig_bar_inv = px.bar(
                    df_resumen_inv, x='Plataforma', y='Ganancia Est. / Mes',
                    color='Ganancia Est. / Mes', color_continuous_scale='Greens',
                    text_auto='.2f'
                )
                fig_bar_inv.update_layout(coloraxis_showscale=False, margin=dict(t=10, b=10, l=10, r=10))
                st.plotly_chart(fig_bar_inv, use_container_width=True)

# =============================================================================
# PESTAÑA 4: PRESUPUESTO 50/30/20
# =============================================================================
with tab_presupuesto:
    st.markdown("### 📊 Presupuesto Mensual (Regla 50 / 30 / 20)")
    st.caption("Planifica tus finanzas sobre tu ingreso total estimado del mes y monitorea el avance quincenal.")

    current_user_id = st.session_state.get("user_id")
    df_raw = obtener_movimientos(current_user_id)

    with st.expander("⚙️ Configurar Ingreso Mensual Base", expanded=False):
        col_inc1, col_inc2 = st.columns(2)
        with col_inc1:
            ingreso_q1 = st.number_input("Ingreso Neto 1.ª Quincena ($)", min_value=0.0, value=10000.0, step=500.0, format="%.2f")
        with col_inc2:
            ingreso_q2 = st.number_input("Ingreso Neto 2.ª Quincena ($)", min_value=0.0, value=10000.0, step=500.0, format="%.2f")
        
        ingreso_mensual_total = ingreso_q1 + ingreso_q2
        st.info(f"💡 **Ingreso Total Estimado del Mes:** {fmt_monto(ingreso_mensual_total)}")

    limite_necesidades = ingreso_mensual_total * 0.50
    limite_deseos = ingreso_mensual_total * 0.30
    limite_ahorro = ingreso_mensual_total * 0.20

    st.markdown("---")

    col_p1, col_p2, col_p3 = st.columns(3)
    col_p1.metric(label="🏠 50% Necesidades / Fijos", value=fmt_monto(limite_necesidades))
    col_p2.metric(label="🎉 30% Deseos / Estilo de Vida", value=fmt_monto(limite_deseos))
    col_p3.metric(label="🛡️ 20% Ahorro / Inversión", value=fmt_monto(limite_ahorro))

    st.markdown("---")

    if not df_raw.empty:
        df_raw['fecha'] = pd.to_datetime(df_raw['fecha'])
        fecha_actual = obtener_fecha_local()
        df_mes = df_raw[(df_raw['fecha'].dt.month == fecha_actual.month) & (df_raw['fecha'].dt.year == fecha_actual.year)].copy()

        mask_gastos = df_mes['tipo'].str.lower().str.contains("gasto|salida|egreso", na=False)
        df_gastos_mes = df_mes[mask_gastos].copy()

        mask_fijos = df_gastos_mes['categoria'].str.lower().str.contains("renta|celular|plan|servicio|luz|agua|despensa", na=False)
        mask_ahorro = df_gastos_mes['tipo'].str.lower().str.contains("inversion|ahorro", na=False) | df_gastos_mes['categoria'].str.lower().str.contains("inversi|ahorro", na=False)
        mask_deseos = ~mask_fijos & ~mask_ahorro

        gasto_fijos_real = df_gastos_mes[mask_fijos]['monto'].sum()
        gasto_ahorro_real = df_gastos_mes[mask_ahorro]['monto'].sum()
        gasto_deseos_real = df_gastos_mes[mask_deseos]['monto'].sum()
    else:
        gasto_fijos_real = 0.0
        gasto_deseos_real = 0.0
        gasto_ahorro_real = 0.0

    st.markdown("#### 📈 Ejecución de tu Presupuesto este Mes")
    col_b1, col_b2, col_b3 = st.columns(3)

    with col_b1:
        st.markdown("**🏠 Gastos Fijos / Necesidades**")
        pct_fijos = min(1.0, gasto_fijos_real / limite_necesidades) if limite_necesidades > 0 else 0
        st.progress(pct_fijos)
        st.caption(f"Gastado: **${gasto_fijos_real:,.2f}** / **${limite_necesidades:,.2f}** ({pct_fijos*100:.1f}%)")

    with col_b2:
        st.markdown("**🎉 Deseos y Salidas**")
        pct_deseos = min(1.0, gasto_deseos_real / limite_deseos) if limite_deseos > 0 else 0
        st.progress(pct_deseos)
        st.caption(f"Gastado: **${gasto_deseos_real:,.2f}** / **${limite_deseos:,.2f}** ({pct_deseos*100:.1f}%)")

    with col_b3:
        st.markdown("**🛡️ Meta de Ahorro e Inversión (20%)**")
        pct_ahorro = min(1.0, gasto_ahorro_real / limite_ahorro) if limite_ahorro > 0 else 0
        st.progress(pct_ahorro)
        st.caption(f"Aportado: **${gasto_ahorro_real:,.2f}** / **${limite_ahorro:,.2f}** ({pct_ahorro*100:.1f}%)")

# =============================================================================
# PESTAÑA 5: BILLETERA Y EFECTIVO
# =============================================================================
with tab_efectivo:
    st.header("👛 Control de Billetera y Efectivo")
    st.caption("Administra los billetes que retiras del cajero o ajusta tu saldo físico sin alterar tu saldo bancario.")

    with st.expander("📥 + Registrar Entrada de Efectivo / Ajuste de Saldo", expanded=False):
        st.subheader("1. 📥 Entrada de Efectivo / Ajuste")
        
        tipo_entrada = st.radio(
            "Origen del Dinero", 
            ["🏦 Retiro de Cajero (Descuenta de Débito)", "💵 Ajuste / Dinero Extra (NO afecta Débito)"],
            key="radio_tipo_entrada_efectivo"
        )

        with st.form("form_retiro_efectivo", clear_on_submit=True):
            monto_retiro = st.number_input("Monto ($)", min_value=1.0, step=10.0, format="%.2f")
            fecha_retiro = st.date_input("Fecha", obtener_fecha_local(), key="fecha_retiro_ef")
            desc_retiro = st.text_input("Detalle / Notas", placeholder="Ej. Cajero Santander")
            
            submit_retiro = st.form_submit_button("💾 Guardar Entrada a Billetera", use_container_width=True)

        if submit_retiro:
            if "Retiro de Cajero" in tipo_entrada:
                tipo_db = "Retiro"
                cat_entrada = "Retiro de Cajero (Débito ➔ Efectivo)"
                desc_ret_final = f"[💳 Tarjeta de Débito (Nómina)] Retiro Cajero: {desc_retiro}".strip()
            else:
                tipo_db = "Ingreso"
                cat_entrada = "Ajuste de Efectivo"
                desc_ret_final = f"[💵 Efectivo] Ajuste de saldo previo en cartera: {desc_retiro}".strip()

            if guardar_movimiento(tipo_db, monto_retiro, cat_entrada, desc_ret_final, fecha_retiro, USER_ID):
                st.success(f"✅ Se agregaron {fmt_monto(monto_retiro)} a tu Billetera.")
                st.rerun()

    with st.expander("🛒 - Registrar Gasto Realizado en Efectivo", expanded=False):
        st.subheader("2. 💸 Registrar Gasto Realizado en Efectivo")
        
        with st.form("form_gasto_efectivo", clear_on_submit=True):
            monto_gasto_e = st.number_input("Monto Gastado ($)", min_value=0.01, step=10.0, format="%.2f")
            cat_gasto_e = st.selectbox("Categoría del Gasto", [
                "Alimentación / Súper", "Transporte / Gasolina", "Ocio / Entretenimiento", 
                "Vivienda / Servicios", "Salud / Gastos Médicos", "Otros Egresos"
            ])
            fecha_gasto_e = st.date_input("Fecha del Gasto", obtener_fecha_local(), key="fecha_gasto_ef")
            desc_gasto_e = st.text_input("Detalle del Gasto", placeholder="Ej. Tacos, Pasaje, etc.")
            
            submit_gasto_e = st.form_submit_button("💸 Registrar Salida de Billetera", use_container_width=True)

        if submit_gasto_e:
            desc_ge_final = f"[💵 Efectivo] {desc_gasto_e}".strip()
            if guardar_movimiento("Egreso", monto_gasto_e, cat_gasto_e, desc_ge_final, fecha_gasto_e, USER_ID):
                st.success(f"✅ Gasto de {fmt_monto(monto_gasto_e)} en {cat_gasto_e} registrado.")
                st.rerun()

    st.markdown("---")

    df_raw_efectivo = obtener_movimientos(USER_ID)

    if not df_raw_efectivo.empty:
        df_raw_efectivo['fecha_dt'] = pd.to_datetime(df_raw_efectivo['fecha'])

        # --- Identificar inicio del ciclo activo para el gasto en efectivo ---
        mask_nomina_ef = (df_raw_efectivo['tipo'] == 'Ingreso') & (df_raw_efectivo['categoria'].str.contains("Nómina", case=False, na=False))
        df_nom_ef = df_raw_efectivo[mask_nomina_ef].sort_values('fecha_dt', ascending=False)
        
        if not df_nom_ef.empty:
            inicio_ciclo_ef = pd.Timestamp(df_nom_ef.iloc[0]['fecha_dt']).normalize()
        else:
            inicio_ciclo_ef = pd.Timestamp(obtener_fecha_local()).replace(day=1).normalize()

        mask_entradas_efectivo = (
            (df_raw_efectivo['tipo'] == 'Retiro') | 
            (df_raw_efectivo['categoria'] == 'Ajuste de Efectivo')
        )
        total_retirado = df_raw_efectivo[mask_entradas_efectivo]['monto'].sum()
        
        mask_gastos_efectivo = (
            mask_es_efectivo(df_raw_efectivo) & (df_raw_efectivo['tipo'] == 'Egreso') & 
            (~mask_entradas_efectivo)
        )
        total_gastado_efectivo = df_raw_efectivo[mask_gastos_efectivo]['monto'].sum()
        saldo_billetera_actual = total_retirado - total_gastado_efectivo

        # --- Cálculo del gasto en efectivo exclusivo del ciclo activo ---
        mask_gastos_efectivo_ciclo = (
            mask_gastos_efectivo & 
            (df_raw_efectivo['fecha_dt'] >= inicio_ciclo_ef)
        )
        gastos_efectivo_ciclo_actual = df_raw_efectivo[mask_gastos_efectivo_ciclo]['monto'].sum()

        st.markdown(f"### 📊 Balance Actual de la Billetera *(Ciclo desde {inicio_ciclo_ef.strftime('%d/%m/%Y')})*")
        
        c_b1, c_b2, c_b3, c_b4 = st.columns(4)
        c_b1.metric("📥 Total Entradas / Retiros", fmt_monto(total_retirado))
        c_b2.metric("💸 Total Gastado Histórico", fmt_monto(total_gastado_efectivo), delta_color="inverse")
        c_b3.metric("👛 Gastado Efectivo (Ciclo)", fmt_monto(gastos_efectivo_ciclo_actual), delta_color="inverse", help="Efectivo consumido solo en esta quincena")
        c_b4.metric("💵 Disponible en Bolsillo / Billetera", fmt_monto(saldo_billetera_actual))

        st.markdown("---")
        st.markdown("### 📋 Historial Exclusivo de Efectivo")
        
        mask_movs_efectivo = mask_entradas_efectivo | mask_gastos_efectivo
        df_hist_efectivo = df_raw_efectivo[mask_movs_efectivo].copy()

        if not df_hist_efectivo.empty:
            df_hist_efectivo['fecha_str'] = df_hist_efectivo['fecha_dt'].dt.strftime('%Y-%m-%d')
            
            with st.expander("🔍 Filtros de Efectivo", expanded=False):
                col_fe1, col_fe2, col_fe3 = st.columns(3)
                with col_fe1:
                    min_fecha_ef = df_hist_efectivo['fecha_dt'].min().date()
                    max_fecha_ef = df_hist_efectivo['fecha_dt'].max().date()
                    f_rango_ef = st.date_input("Rango de Fechas", [min_fecha_ef, max_fecha_ef], key="f_rango_ef")
                with col_fe2:
                    tipos_efectivo = ["Todos"] + list(df_hist_efectivo['tipo'].unique())
                    f_tipo_ef = st.selectbox("Tipo de Operación", tipos_efectivo, key="f_tipo_ef")
                with col_fe3:
                    f_texto_ef = st.text_input("Buscar en Detalle / Categoría", "", key="f_texto_ef")

            if isinstance(f_rango_ef, (list, tuple)) and len(f_rango_ef) == 2:
                df_hist_efectivo = df_hist_efectivo[
                    (df_hist_efectivo['fecha_dt'].dt.date >= f_rango_ef[0]) & 
                    (df_hist_efectivo['fecha_dt'].dt.date <= f_rango_ef[1])
                ]
            if f_tipo_ef != "Todos":
                df_hist_efectivo = df_hist_efectivo[df_hist_efectivo['tipo'] == f_tipo_ef]
            if f_texto_ef:
                df_hist_efectivo = df_hist_efectivo[
                    df_hist_efectivo['descripcion'].str.contains(f_texto_ef, case=False, na=False) |
                    df_hist_efectivo['categoria'].str.contains(f_texto_ef, case=False, na=False)
                ]

            config_ef_cols = {
                "id": st.column_config.NumberColumn("ID", format="%d"),
                "fecha_str": "Fecha",
                "tipo": "Operación",
                "categoria": "Categoría",
                "monto": st.column_config.NumberColumn("Monto ($)", format="$%.2f"),
                "descripcion": "Detalle"
            }

            if ocultar_saldos:
                df_hist_show = df_hist_efectivo.copy()
                df_hist_show['monto'] = "••••••"
                st.dataframe(df_hist_show[['id', 'fecha_str', 'tipo', 'categoria', 'monto', 'descripcion']], column_config=config_ef_cols, use_container_width=True, hide_index=True)
            else:
                st.dataframe(df_hist_efectivo[['id', 'fecha_str', 'tipo', 'categoria', 'monto', 'descripcion']], column_config=config_ef_cols, use_container_width=True, hide_index=True)

            st.markdown("---")
            st.markdown("### 🛠️ Modificar o Eliminar Registro de Efectivo")
            
            lista_ids_efectivo = df_hist_efectivo['id'].tolist()
            if lista_ids_efectivo:
                id_sel_ef = st.selectbox("Selecciona el ID del registro a gestionar:", lista_ids_efectivo, key="sb_id_efectivo")
                row_sel_ef = df_hist_efectivo[df_hist_efectivo['id'] == id_sel_ef].iloc[0]
                
                if "mostrar_edit_ef" not in st.session_state:
                    st.session_state.mostrar_edit_ef = False

                col_btn1, col_btn2 = st.columns(2)
                with col_btn1:
                    if st.button("✏️ Editar Registro", use_container_width=True, key="btn_abrir_edit_ef"):
                        st.session_state.mostrar_edit_ef = True
                with col_btn2:
                    if st.button("🗑️ Eliminar Registro", use_container_width=True, type="secondary", key="btn_del_ef"):
                        st.session_state.confirmar_del_ef = True

                if st.session_state.get("confirmar_del_ef", False):
                    st.warning(f"⚠️ ¿Estás seguro de que deseas eliminar el registro ID **{id_sel_ef}** ({row_sel_ef['descripcion']} - {fmt_monto(row_sel_ef['monto'])})?")
                    c_del_confirm, c_del_cancel = st.columns(2)
                    with c_del_confirm:
                        if st.button("🔴 Sí, Eliminar Definitivamente", use_container_width=True, type="primary"):
                            if eliminar_movimiento(id_sel_ef, USER_ID):
                                st.session_state.confirmar_del_ef = False
                                st.success("✅ Registro eliminado correctamente.")
                                st.rerun()
                    with c_del_cancel:
                        if st.button("❌ Cancelar Eliminación", use_container_width=True):
                            st.session_state.confirmar_del_ef = False
                            st.info("Operación cancelada.")
                            st.rerun()

                if st.session_state.mostrar_edit_ef:
                    st.info(f"Editando registro ID #{id_sel_ef}")
                    with st.form("form_editar_efectivo"):
                        e_monto = st.number_input("Monto ($)", value=float(row_sel_ef['monto']), min_value=0.01, step=10.0, format="%.2f")
                        e_fecha = st.date_input("Fecha", pd.to_datetime(row_sel_ef['fecha']).date())
                        cats_ef = opciones_categoria(str(row_sel_ef['tipo']), str(row_sel_ef['categoria']))
                        e_categoria = st.selectbox(
                            "Categoría", cats_ef,
                            index=cats_ef.index(row_sel_ef['categoria']) if row_sel_ef['categoria'] in cats_ef else 0
                        )
                        e_desc = st.text_input("Descripción / Detalle", value=str(row_sel_ef['descripcion']))
                        
                        c_edit_save, c_edit_cancel = st.columns(2)
                        with c_edit_save:
                            submit_edit = st.form_submit_button("💾 Guardar Cambios", use_container_width=True, type="primary")
                        with c_edit_cancel:
                            cancel_edit = st.form_submit_button("❌ Cancelar Modificación", use_container_width=True)

                        if submit_edit:
                            if actualizar_movimiento_db(id_sel_ef, row_sel_ef['tipo'], e_monto, e_categoria, e_desc, e_fecha, USER_ID):
                                st.session_state.mostrar_edit_ef = False
                                st.success("✅ Registro actualizado con éxito.")
                                st.rerun()
                                
                        if cancel_edit:
                            st.session_state.mostrar_edit_ef = False
                            st.info("Modificación cancelada.")
                            st.rerun()
            else:
                st.info("No hay registros que coincidan con los filtros seleccionados.")
        else:
            st.info("Aún no tienes movimientos registrados en efectivo.")
    else:
        st.info("No hay datos suficientes para calcular el balance de la billetera.")
