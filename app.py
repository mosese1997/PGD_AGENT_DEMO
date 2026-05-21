"""
PGD Agent — GOV.CO 风格前端
============================
遵循 Colombia GOV.CO Kit UI 9.2 设计系统：
  主色 #3366CC（政府蓝）  辅色 #004884（深蓝）
  背景 #F0F4F9（浅灰蓝）  强调 #C11E2A（哥伦比亚红）
  字体 Work Sans / Montserrat

跑法：
    export HUAWEI_MAAS_KEY="你的华为云MaaS密钥"
    streamlit run app.py --server.port 8501
"""

import os, streamlit as st
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

# 加载 .env（项目目录下）
from pathlib import Path
_dotenv = Path(__file__).parent / ".env"
if _dotenv.exists():
    for line in _dotenv.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from pgd_graph import build_pgd_graph
from state import PGDState

# ── GOV.CO Design Tokens ──────────────────────────────────────────────
GOVCO = {
    "primary": "#3366CC",
    "primary_dark": "#004884",
    "accent": "#C11E2A",
    "bg": "#F0F4F9",
    "bg_white": "#FFFFFF",
    "text_dark": "#1B1B1B",
    "text_muted": "#4B4B4B",
    "border": "#D6D6D6",
    "success": "#28A745",
    "warning": "#FFC107",
    "danger": "#DC3545",
    "info": "#17A2B8",
}

# ── Inject GOV.CO CSS ─────────────────────────────────────────────────
def inject_govco_css():
    st.markdown(f"""<style>
    /* ── Global ── */
    @import url('https://fonts.googleapis.com/css2?family=Work+Sans:wght@400;600;700&family=Montserrat:wght@400;500;600&display=swap');

    html, body, [class*="stApp"] {{
        font-family: 'Montserrat', sans-serif;
        background: {GOVCO["bg"]};
        color: {GOVCO["text_dark"]};
    }}
    h1, h2, h3, h4, h5, h6 {{
        font-family: 'Work Sans', sans-serif;
        color: {GOVCO["primary_dark"]};
    }}

    /* ── Top Bar (barra superior GOV.CO) ── */
    .govco-topbar {{
        background: {GOVCO["primary_dark"]};
        color: white;
        padding: 0.6rem 2rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-family: 'Work Sans', sans-serif;
        font-size: 0.85rem;
        border-bottom: 4px solid {GOVCO["accent"]};
    }}
    .govco-topbar .entidad {{
        font-weight: 700;
        font-size: 1rem;
        letter-spacing: 0.02em;
    }}
    .govco-topbar .links a {{
        color: rgba(255,255,255,0.85);
        text-decoration: none;
        margin-left: 1.2rem;
        font-size: 0.8rem;
    }}
    .govco-topbar .links a:hover {{
        color: white;
        text-decoration: underline;
    }}

    /* ── Breadcrumb ── */
    .govco-breadcrumb {{
        background: white;
        padding: 0.5rem 2rem;
        border-bottom: 1px solid {GOVCO["border"]};
        font-size: 0.8rem;
        color: {GOVCO["text_muted"]};
    }}
    .govco-breadcrumb a {{
        color: {GOVCO["primary"]};
        text-decoration: none;
    }}

    /* ── Cards ── */
    .govco-card {{
        background: white;
        border-radius: 8px;
        border: 1px solid {GOVCO["border"]};
        box-shadow: 0 1px 3px rgba(0,0,0,0.06);
        padding: 1.25rem 1.5rem;
        margin-bottom: 1rem;
    }}
    .govco-card-title {{
        font-family: 'Work Sans', sans-serif;
        font-weight: 700;
        font-size: 1rem;
        color: {GOVCO["primary_dark"]};
        margin-bottom: 0.5rem;
        border-bottom: 2px solid {GOVCO["primary"]};
        padding-bottom: 0.35rem;
    }}

    /* ── Metric Badge ── */
    .govco-metric {{
        background: {GOVCO["bg"]};
        border-left: 4px solid {GOVCO["primary"]};
        padding: 0.6rem 1rem;
        border-radius: 4px;
        margin-bottom: 0.5rem;
    }}
    .govco-metric-label {{
        font-size: 0.75rem;
        color: {GOVCO["text_muted"]};
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    .govco-metric-value {{
        font-family: 'Work Sans', sans-serif;
        font-weight: 700;
        font-size: 1.3rem;
        color: {GOVCO["primary_dark"]};
    }}

    /* ── Status Chip ── */
    .govco-chip {{
        display: inline-block;
        padding: 0.2rem 0.7rem;
        border-radius: 12px;
        font-size: 0.75rem;
        font-weight: 600;
        margin-right: 0.4rem;
    }}
    .chip-pending   {{ background: #E8E8E8; color: #666; }}
    .chip-running   {{ background: #FFF3CD; color: #856404; }}
    .chip-completed {{ background: #D4EDDA; color: #155724; }}
    .chip-interrupted {{ background: #F8D7DA; color: #721C24; }}

    /* ── Buttons ── */
    .stButton > button {{
        border-radius: 6px;
        font-family: 'Work Sans', sans-serif;
        font-weight: 600;
    }}
    .stButton > button[kind="primary"] {{
        background: {GOVCO["primary"]};
        border: none;
    }}
    .stButton > button[kind="primary"]:hover {{
        background: {GOVCO["primary_dark"]};
    }}

    /* ── Sidebar ── */
    section[data-testid="stSidebar"] {{
        background: {GOVCO["bg_white"]};
        border-right: 2px solid {GOVCO["primary"]};
    }}
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3 {{
        color: {GOVCO["primary_dark"]};
    }}

    /* ── Footer (pie de página GOV.CO) ── */
    .govco-footer {{
        background: {GOVCO["primary_dark"]};
        color: rgba(255,255,255,0.8);
        padding: 1.2rem 2rem;
        font-size: 0.78rem;
        margin-top: 2rem;
        border-top: 4px solid {GOVCO["accent"]};
    }}
    .govco-footer a {{
        color: rgba(255,255,255,0.9);
        text-decoration: none;
    }}
    .govco-footer .entidad-name {{
        font-family: 'Work Sans', sans-serif;
        font-weight: 700;
        color: white;
        font-size: 0.9rem;
    }}

    /* ── Tabs ── */
    .stTabs [data-baseweb="tab-list"] {{
        gap: 0;
    }}
    .stTabs [data-baseweb="tab"] {{
        font-family: 'Work Sans', sans-serif;
        font-weight: 600;
        color: {GOVCO["text_muted"]};
    }}
    .stTabs [aria-selected="true"] {{
        color: {GOVCO["primary"]};
        border-bottom: 3px solid {GOVCO["primary"]};
    }}

    /* ── Override Streamlit default title ── */
    [data-testid="stHeader"] {{
        background: transparent;
    }}
    </style>""", unsafe_allow_html=True)


# ── GOV.CO Top Bar ────────────────────────────────────────────────────
def render_topbar():
    st.markdown(f"""<div class="govco-topbar">
        <span class="entidad">🏛️ Archivo General de la Nación — PGD Agent</span>
        <span class="links">
            <a href="#">Inicio</a>
            <a href="#">TRD</a>
            <a href="#">FUID</a>
            <a href="#">Ayuda</a>
        </span>
    </div>""", unsafe_allow_html=True)


# ── GOV.CO Breadcrumb ─────────────────────────────────────────────────
def render_breadcrumb():
    st.markdown("""<div class="govco-breadcrumb">
        <a href="#">Inicio</a> &rsaquo;
        <a href="#">Gestión Documental</a> &rsaquo;
        <strong>Procesamiento PGD</strong>
    </div>""", unsafe_allow_html=True)


# ── GOV.CO Footer ─────────────────────────────────────────────────────
def render_footer():
    st.markdown("""<div class="govco-footer">
        <div style="display:flex;justify-content:space-between;align-items:center;">
            <div>
                <div class="entidad-name">Archivo General de la Nación</div>
                <div>República de Colombia — Ministro del Interior</div>
                <div>NIT: 860.041.695-1 | Carrera 6 # 6-45, Bogotá D.C.</div>
            </div>
            <div style="text-align:right;">
                <div>GOV.CO Kit UI 9.2</div>
                <div><a href="https://www.gov.co" target="_blank">www.gov.co</a></div>
                <div>Powered by LangGraph + 华为云 MaaS</div>
            </div>
        </div>
    </div>""", unsafe_allow_html=True)


# ── Card Helper ───────────────────────────────────────────────────────
def card(title: str, body_html: str):
    st.markdown(f"""<div class="govco-card">
        <div class="govco-card-title">{title}</div>
        {body_html}
    </div>""", unsafe_allow_html=True)


# ── Metric Helper ─────────────────────────────────────────────────────
def metric_badge(label: str, value: str):
    st.markdown(f"""<div class="govco-metric">
        <div class="govco-metric-label">{label}</div>
        <div class="govco-metric-value">{value}</div>
    </div>""", unsafe_allow_html=True)


# ── Status Chip ───────────────────────────────────────────────────────
CHIP_MAP = {
    "pending":     ("chip-pending", "Pendiente"),
    "running":     ("chip-running", "Ejecutando"),
    "completed":   ("chip-completed", "Completado"),
    "interrupted": ("chip-interrupted", "Pausado"),
}

def status_chip(status: str):
    css_class, label = CHIP_MAP.get(status, ("chip-pending", status))
    return f'<span class="govco-chip {css_class}">{label}</span>'


# ----------------------------------------------------------------------
# Page config & CSS
# ----------------------------------------------------------------------
st.set_page_config(page_title="PGD Agent — GOV.CO", page_icon="🏛️", layout="wide")
inject_govco_css()

# ----------------------------------------------------------------------
# Session state
# ----------------------------------------------------------------------
if "pgd_app" not in st.session_state:
    st.session_state.pgd_app = build_pgd_graph(checkpointer=MemorySaver())

for key, default in [
    ("current_state", {}),
    ("processing_log", []),
    ("thread_id", None),
    ("interrupted", False),
    ("interrupt_payload", None),
    ("completed", False),
    ("node_progress", {
        "ocr": "pending", "classify": "pending", "human_review": "pending",
        "retention": "pending", "build_fuid": "pending",
    }),
]:
    if key not in st.session_state:
        st.session_state[key] = default

# ----------------------------------------------------------------------
# Mermaid flow chart
# ----------------------------------------------------------------------
def render_flow_chart(node_progress: dict):
    node_styles = {
        "pending":    f"fill:#E8E8E8,stroke:#bbb,color:#888",
        "running":    f"fill:#FFF3CD,stroke:#FFC107,color:#333",
        "completed":  f"fill:#D4EDDA,stroke:#28A745,color:#333",
        "interrupted":f"fill:#F8D7DA,stroke:#DC3545,color:#333",
    }
    style_defs = []
    for node, status in node_progress.items():
        idx = list(node_progress.keys()).index(node)
        style_defs.append(f"    style {node} {node_styles[status]}")

    mermaid = f"""graph TD
    START([Inicio]) --> ocr[📄 OCR Extracción]
    ocr --> classify[🏷️ Clasificación TRD]
    classify -->|Confianza ≥ 0.75| retention[⏳ Retención]
    classify -->|Confianza < 0.75| human_review[⏸️ Revisión Humana]
    human_review -->|aprobar / reclasificar| retention
    human_review -->|rechazar| ocr
    retention --> build_fuid[📋 Generar FUID]
    build_fuid --> END([Fin])

    style START fill-opacity:0
    style END fill:{GOVCO['primary']},color:white
"""
    mermaid += "\n".join(style_defs)

    html = f"""<html><body>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{startOnLoad:true,theme:'base',flowchart:{{curve:'linear'}}}});</script>
<pre class="mermaid">
{mermaid}
</pre>
</body></html>"""
    st.components.v1.html(html, height=320)


# ----------------------------------------------------------------------
# Node progress panel (card style)
# ----------------------------------------------------------------------
def render_node_progress(node_progress: dict):
    node_labels = {
        "ocr": "OCR Extracción",
        "classify": "Clasificación TRD",
        "human_review": "Revisión Humana",
        "retention": "Retención",
        "build_fuid": "Generar FUID",
    }
    rows = ""
    for node, status in node_progress.items():
        rows += f"""<tr>
            <td style="padding:0.4rem 0.8rem;font-weight:500;">{node_labels.get(node, node)}</td>
            <td style="padding:0.4rem 0.8rem;">{status_chip(status)}</td>
        </tr>"""
    card("Progreso del Proceso", f'<table style="width:100%;border-collapse:collapse;">{rows}</table>')


# ----------------------------------------------------------------------
# State panel
# ----------------------------------------------------------------------
def render_state_panel(state: dict):
    if not state:
        st.info("No se ha iniciado el procesamiento. Ingrese una ruta de archivo y presione 'Iniciar Procesamiento'.")
        return

    field_groups = {
        "Entrada": ["file_path"],
        "OCR": ["raw_text", "ocr_confidence"],
        "Clasificación": ["serie", "subserie", "codigo", "classify_confidence"],
        "Retención": ["tiempo_gestion", "tiempo_central", "disposicion_final"],
        "Revisión Humana": ["needs_human_review", "human_decision", "review_count"],
        "Resultado FUID": ["fuid_record"],
    }

    for group_name, fields in field_groups.items():
        has_data = any(state.get(f) is not None for f in fields)
        if not has_data:
            continue
        body = ""
        for f in fields:
            val = state.get(f)
            if val is not None:
                if isinstance(val, dict):
                    import json
                    body += f'<div style="margin:0.3rem 0;"><strong>{f}:</strong><pre style="background:{GOVCO["bg"]};padding:0.5rem;border-radius:4px;font-size:0.8rem;">{json.dumps(val, ensure_ascii=False, indent=2)}</pre></div>'
                elif isinstance(val, list):
                    items = "".join(f"<li>{item}</li>" for item in val)
                    body += f'<div style="margin:0.3rem 0;"><strong>{f}:</strong><ul>{items}</ul></div>'
                else:
                    body += f'<div style="margin:0.3rem 0;"><strong>{f}:</strong> {val}</div>'
        card(group_name, body)


# ----------------------------------------------------------------------
# FUID result card
# ----------------------------------------------------------------------
def render_fuid_card(state: dict):
    fuid = state.get("fuid_record")
    if not fuid:
        return
    left = ["serie", "subserie", "codigo", "fechas_extremas"]
    right = ["soporte", "tiempo_gestion", "tiempo_central", "disposicion_final"]
    body = '<div style="display:flex;gap:2rem;">'
    body += '<div style="flex:1;">'
    for f in left:
        body += f'<div style="margin:0.3rem 0;"><strong>{f}:</strong> {fuid.get(f, "—")}</div>'
    body += '</div><div style="flex:1;">'
    for f in right:
        body += f'<div style="margin:0.3rem 0;"><strong>{f}:</strong> {fuid.get(f, "—")}</div>'
    body += '</div></div>'
    card("📋 Registro FUID", body)


# ----------------------------------------------------------------------
# Interrupt review panel
# ----------------------------------------------------------------------
def render_review_panel(payload: dict, thread_id: str):
    clasificacion = payload.get("clasificacion_modelo", {})
    documento = payload.get("documento", {})

    # Warning banner
    st.markdown(f"""<div style="background:#FFF3CD;border-left:4px solid {GOVCO['accent']};
        padding:0.8rem 1.2rem;border-radius:4px;margin-bottom:1rem;">
        <strong style="color:{GOVCO['accent']};">⚠️ Revisión Humana Requerida</strong><br>
        <span style="font-size:0.85rem;">La confianza de clasificación está por debajo del umbral (0.75).</span>
    </div>""", unsafe_allow_html=True)

    # Document info card
    doc_body = f"""<div style="display:flex;gap:2rem;align-items:center;">
        <div style="flex:2;">
            <div><strong>Archivo:</strong> {documento.get('file_path', '—')}</div>
        </div>
        <div style="flex:1;">"""
    doc_body += metric_badge("Clasificación del Modelo", clasificacion.get("serie", "—"))
    doc_body += metric_badge("Confianza", f"{clasificacion.get('confidence', 0):.2f}")
    doc_body += "</div></div>"

    preview = documento.get("texto_preview", "")
    if preview:
        doc_body += f'<details style="margin-top:0.5rem;"><summary style="cursor:pointer;color:{GOVCO["primary"]};font-weight:600;">Vista previa del documento</summary><pre style="background:{GOVCO["bg"]};padding:0.8rem;border-radius:4px;font-size:0.8rem;margin-top:0.5rem;">{preview}</pre></details>'

    card("Documento en Revisión", doc_body)

    # Action buttons
    col_a, col_r, col_j = st.columns(3)

    with col_a:
        if st.button("✅ Aprobar", use_container_width=True, key="btn_approve"):
            decision = {
                "action": "approve",
                "serie": clasificacion.get("serie"),
                "subserie": clasificacion.get("subserie"),
                "codigo": clasificacion.get("codigo"),
                "reviewer": "streamlit_user",
            }
            _resume_graph(thread_id, decision)

    with col_r:
        new_serie = st.selectbox(
            "Corregir clasificación",
            ["Actas", "Contratos", "Resoluciones", "Historias Laborales", "Derechos de Petición"],
            key="reclassify_serie",
        )
        codigo_map = {
            "Actas": "100", "Contratos": "200", "Resoluciones": "300",
            "Historias Laborales": "400", "Derechos de Petición": "500",
        }
        if st.button("✏️ Reclasificar", use_container_width=True, key="btn_reclassify"):
            decision = {
                "action": "reclassify",
                "serie": new_serie,
                "subserie": "—",
                "codigo": codigo_map.get(new_serie, "?"),
                "reviewer": "streamlit_user",
            }
            _resume_graph(thread_id, decision)

    with col_j:
        if st.button("❌ Rechazar", use_container_width=True, key="btn_reject"):
            decision = {
                "action": "reject",
                "reviewer": "streamlit_user",
                "comment": "Calidad OCR deficiente, requiere re-extracción",
            }
            _resume_graph(thread_id, decision)


def _resume_graph(thread_id: str, decision: dict):
    config = {"configurable": {"thread_id": thread_id}}
    result = st.session_state.pgd_app.invoke(Command(resume=decision), config)

    st.session_state.node_progress["human_review"] = "completed"
    st.session_state.node_progress["retention"] = "completed"
    st.session_state.node_progress["build_fuid"] = "completed"

    if "__interrupt__" in result:
        st.session_state.interrupted = True
        st.session_state.interrupt_payload = result["__interrupt__"][0].value
    else:
        st.session_state.interrupted = False
        st.session_state.interrupt_payload = None
        st.session_state.completed = True
        st.session_state.current_state = result
        st.session_state.processing_log = result.get("processing_log", [])

    st.rerun()


# ----------------------------------------------------------------------
# Audit log panel
# ----------------------------------------------------------------------
def render_audit_log(log: list):
    if not log:
        st.info("Sin registros. Presione 'Iniciar Procesamiento' para comenzar.")
        return
    rows = ""
    for i, entry in enumerate(log, 1):
        rows += f'<tr><td style="padding:0.3rem 0.8rem;color:{GOVCO["text_muted"]};font-size:0.8rem;">{i}</td><td style="padding:0.3rem 0.8rem;">{entry}</td></tr>'
    card("Registro de Auditoría", f'<table style="width:100%;border-collapse:collapse;">{rows}</table>')


# ======================================================================
# MAIN LAYOUT
# ======================================================================

# ── Top bar ──
render_topbar()

# ── Breadcrumb ──
render_breadcrumb()

# ── Page title ──
st.markdown(f"""<div style="padding:1rem 0 0.5rem 0;">
    <h1 style="margin:0;font-family:'Work Sans',sans-serif;color:{GOVCO['primary_dark']};">
        Gestión Documental — PGD Agent
    </h1>
    <p style="margin:0.2rem 0 0 0;color:{GOVCO['text_muted']};font-size:0.9rem;">
        LangGraph + 华为云 MaaS (GLM-5.1) &nbsp;|&nbsp; Datos no salen del país
    </p>
</div>""", unsafe_allow_html=True)

# ── Sidebar ──
with st.sidebar:
    st.markdown(f"""<h2 style="font-family:'Work Sans',sans-serif;color:{GOVCO['primary_dark']};
        border-bottom:2px solid {GOVCO['primary']};padding-bottom:0.3rem;">
        ⚙️ Configuración</h2>""", unsafe_allow_html=True)

    file_path = st.text_input(
        "Ruta del archivo",
        value="/archivos/acta_012_concejo.pdf",
        help="Ruta del documento escaneado",
    )

    st.divider()

    if st.button("🚀 Iniciar Procesamiento", type="primary", use_container_width=True):
        st.session_state.completed = False
        st.session_state.interrupted = False
        st.session_state.interrupt_payload = None
        st.session_state.current_state = {}
        st.session_state.processing_log = []
        st.session_state.node_progress = {
            "ocr": "pending", "classify": "pending", "human_review": "pending",
            "retention": "pending", "build_fuid": "pending",
        }
        st.session_state.llm_stream_buffer = ""

        import uuid
        thread_id = f"doc-{uuid.uuid4().hex[:8]}"
        st.session_state.thread_id = thread_id
        config = {"configurable": {"thread_id": thread_id}}

        with st.status("Procesando documento...", expanded=True) as status:
            step_ocr = status.empty()
            step_cls = status.empty()
            step_llm = status.empty()

            step_ocr.markdown(f"📄 **OCR Extracción** — en curso...")
            st.session_state.node_progress["ocr"] = "running"
            result = st.session_state.pgd_app.invoke(
                {"file_path": file_path, "processing_log": []}, config
            )

            step_ocr.markdown(f"📄 **OCR Extracción** — ✅ completado")
            step_cls.markdown(f"🏷️ **Clasificación TRD** — ✅ completado")
            if st.session_state.llm_stream_buffer:
                step_llm.markdown(
                    f'<div style="background:{GOVCO["bg"]};padding:0.5rem;border-radius:4px;'
                    f'font-family:monospace;font-size:0.8rem;margin-top:0.3rem;">'
                    f'{st.session_state.llm_stream_buffer}</div>',
                    unsafe_allow_html=True
                )
            status.update(label="Procesamiento completado", state="complete")

        if "__interrupt__" in result:
            st.session_state.node_progress["ocr"] = "completed"
            st.session_state.node_progress["classify"] = "completed"
            st.session_state.node_progress["human_review"] = "interrupted"
            st.session_state.interrupted = True
            st.session_state.interrupt_payload = result["__interrupt__"][0].value
            st.session_state.current_state = result
            st.session_state.processing_log = result.get("processing_log", [])
        else:
            st.session_state.node_progress["ocr"] = "completed"
            st.session_state.node_progress["classify"] = "completed"
            st.session_state.node_progress["retention"] = "completed"
            st.session_state.node_progress["build_fuid"] = "completed"
            st.session_state.completed = True
            st.session_state.current_state = result
            st.session_state.processing_log = result.get("processing_log", [])

        st.rerun()

    st.divider()
    render_node_progress(st.session_state.node_progress)

# ── Main content ──
tab_flow, tab_state, tab_log = st.tabs(["📊 Diagrama de Flujo", "📋 Estado", "📜 Auditoría"])

with tab_flow:
    render_flow_chart(st.session_state.node_progress)

    if st.session_state.interrupted and st.session_state.interrupt_payload:
        st.divider()
        render_review_panel(
            st.session_state.interrupt_payload,
            st.session_state.thread_id,
        )

    if st.session_state.completed:
        st.divider()
        render_fuid_card(st.session_state.current_state)

with tab_state:
    render_state_panel(st.session_state.current_state)

with tab_log:
    render_audit_log(st.session_state.processing_log)

# ── Footer ──
render_footer()
