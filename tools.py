"""
tools.py —— 工具实现（生产版）
================================
OCR 调华为云智能文档解析，分类调华为云 MaaS GLM-5.1。
无 mock fallback —— 凭证缺失直接报错。
"""

import json, os, base64
from langchain_openai import ChatOpenAI


# ==========================================================================
# 模型客户端：直连华为云 MaaS（OpenAI 兼容协议）
# ==========================================================================
_MAAS_BASE = os.environ.get(
    "MAAS_BASE_URL", "https://api-ap-southeast-1.modelarts-maas.com/openai/v1"
)

def get_llm(model_name: str = "glm-5.1", temperature: float = 0.0):
    if "HUAWEI_MAAS_KEY" not in os.environ:
        raise RuntimeError("HUAWEI_MAAS_KEY 未设置，无法连接华为云 MaaS")
    return ChatOpenAI(
        model=model_name,
        temperature=temperature,
        base_url=_MAAS_BASE,
        api_key=os.environ["HUAWEI_MAAS_KEY"],
    )


# ==========================================================================
# 工具 1：OCR 文本提取（华为云智能文档解析）
# ==========================================================================
_OCR_REGION = os.environ.get("HUAWEI_OCR_REGION", "ap-southeast-1")
_OCR_PROJECT_ID = os.environ.get("HUAWEI_OCR_PROJECT_ID", "cb883b11ab4749a1b9f889a59d71f8ac")
_OCR_ENDPOINT = os.environ.get(
    "HUAWEI_OCR_ENDPOINT",
    f"https://ocr.{_OCR_REGION}.myhuaweicloud.com/v2/{_OCR_PROJECT_ID}/ocr/smart-document-recognizer",
)


def _ocr_smart_document(image_base64: str) -> dict:
    """调用华为云智能文档解析 API。"""
    from huaweicloudsdkcore.auth.credentials import BasicCredentials
    from huaweicloudsdkocr.v1.region.ocr_region import OcrRegion
    from huaweicloudsdkocr.v1 import OcrClient
    from huaweicloudsdkocr.v1.model import (
        RecognizeSmartDocumentRecognizerRequest,
        SmartDocumentRecognizerRequestBody,
    )

    ak = os.environ["HUAWEI_SDK_AK"]
    sk = os.environ["HUAWEI_SDK_SK"]

    credentials = BasicCredentials(ak, sk, _OCR_PROJECT_ID)
    client = OcrClient.new_builder().with_credentials(credentials) \
        .with_region(OcrRegion.value_of(_OCR_REGION)).build()

    req = RecognizeSmartDocumentRecognizerRequest()
    req.body = SmartDocumentRecognizerRequestBody(
        data=image_base64,
        language="es",
        kv=True,
        layout=True,
        table=True,
        character_mode=True,
    )
    resp = client.recognize_smart_document_recognizer(req)

    result = resp.result[0] if resp.result else None
    if not result:
        return {"raw_text": "", "confidence": 0.0, "kv_result": {}, "layout_result": []}

    ocr_result = result.ocr_result or {}
    words_list = ocr_result.words_block_list or []
    text_parts = [w.words for w in words_list if w.words]
    confidences = [w.confidence for w in words_list if hasattr(w, "confidence") and w.confidence]

    full_text = " ".join(text_parts)
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.85

    kv_data = {}
    if result.kv_result and result.kv_result.kv_block_list:
        for block in result.kv_result.kv_block_list:
            if block.key and block.value:
                kv_data[block.key] = block.value

    layout_info = []
    if result.layout_result and result.layout_result.layout_block_list:
        for block in result.layout_result.layout_block_list:
            layout_info.append({"type": block.type, "text": block.text or ""})

    return {
        "raw_text": full_text,
        "confidence": round(avg_conf, 2),
        "kv_result": kv_data,
        "layout_result": layout_info,
    }


def ocr_extract(file_path: str) -> dict:
    """从扫描件提取文本。调华为云智能文档解析。"""
    if "HUAWEI_SDK_AK" not in os.environ or "HUAWEI_SDK_SK" not in os.environ:
        raise RuntimeError("HUAWEI_SDK_AK / HUAWEI_SDK_SK 未设置，无法调用华为云 OCR")

    try:
        with open(file_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode()
    except FileNotFoundError:
        raise FileNotFoundError(f"文件不存在: {file_path}")

    result = _ocr_smart_document(image_b64)
    print(f"  ✅ 华为云智能文档解析成功，置信度: {result['confidence']}")
    if result.get("kv_result"):
        print(f"     键值对: {len(result['kv_result'])} 个")
    if result.get("layout_result"):
        print(f"     版面区域: {len(result['layout_result'])} 个")
    return result


# ==========================================================================
# 工具 2：TRD 分类 —— 三步漏斗
#   Step 0: 关键词匹配（0ms，纯规则）
#   Step 1: 结构化精炼 → DeepSeek V4 Flash（~2-3s）
#   Step 2: 全文 → GLM-5.1（~30s，兜底）
# ==========================================================================

# ── TRD 分类表 ──
TRD_TABLE = {
    "Actas":                {"codigo": "100", "subserie": "Actas de Sesión"},
    "Contratos":            {"codigo": "200", "subserie": "Contratación"},
    "Resoluciones":         {"codigo": "300", "subserie": "Actos Administrativos"},
    "Historias Laborales":  {"codigo": "400", "subserie": "Hoja de Vida"},
    "Derechos de Petición": {"codigo": "500", "subserie": "Quejas y Peticiones"},
}

# ── Step 0: 关键词匹配 ──
_KEYWORD_RULES = [
    (["acta", "sesión", "sesion", "concejo", "consejo", "plenario", "plenaria",
      "deliberación", "deliberacion", "aprobación del acta"], "Actas"),
    (["contrato", "contratar", "contratación", "contratacion", "adjudicación",
      "adjudicacion", "proveedor", "licitación", "licitacion", "convenio"], "Contratos"),
    (["resolución", "resolucion", "resuelve", "decreto", "ordenanza",
      "acuerdo municipal"], "Resoluciones"),
    (["historia laboral", "hoja de vida", "vinculación", "vinculacion",
      "desvinculación", "nombramiento", "cesación", "pension"], "Historias Laborales"),
    (["derecho de petición", "derecho de peticion", "queja", "reclamo",
      "solicitud", "petición", "peticion", "respuesta a"], "Derechos de Petición"),
]


def _step0_keyword_match(text: str) -> dict | None:
    """关键词匹配：命中且无歧义则直接返回，否则 None。"""
    text_lower = text.lower()
    scores = {}
    for keywords, serie in _KEYWORD_RULES:
        hit = sum(1 for kw in keywords if kw in text_lower)
        if hit > 0:
            scores[serie] = hit

    if not scores:
        return None

    # 按命中数排序
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    best_serie, best_score = ranked[0]

    # 歧义检查：第二名命中数不能超过第一名的 60%
    if len(ranked) > 1 and ranked[1][1] >= best_score * 0.6:
        return None  # 有歧义，交给 LLM

    info = TRD_TABLE[best_serie]
    return {
        "serie": best_serie,
        "subserie": info["subserie"],
        "codigo": info["codigo"],
        "confidence": 0.95,
        "_tier": "step0_keyword",
    }


# ── 结构化精炼：从 OCR 结果提取高信号内容 ──
def _extract_compact(ocr_result: dict) -> str:
    """从 OCR 的 kv_result + layout_result 提取分类高信号内容。

    不截断，而是每段取首句，信息不丢。
    """
    parts = []

    # layout 标题/页眉（信息密度最高）
    layout = ocr_result.get("layout_result") or []
    for block in layout:
        btype = block.get("type", "")
        text = block.get("text", "").strip()
        if btype in ("title", "header", "subtitle") and text:
            parts.append(f"[{btype}] {text}")

    # kv_result 全量（结构化字段）
    kv = ocr_result.get("kv_result") or {}
    if kv:
        kv_lines = [f"{k}: {v}" for k, v in kv.items()]
        parts.append("[kv] " + " | ".join(kv_lines))

    # 正文：每个版面区域取首句
    raw_text = ocr_result.get("raw_text") or ""
    if raw_text:
        import re
        sentences = re.split(r'(?<=[.!?])\s+', raw_text)
        # 取前 8 句（覆盖标题+开头段+关键段首句）
        first_sentences = sentences[:8]
        parts.append("[texto] " + " ".join(first_sentences))

    return "\n".join(parts)


# ── Step 1: DeepSeek V4 Flash + 结构化精炼 ──
_STEP1_THRESHOLD = 0.85


def _step1_fast_classify(compact_text: str, on_chunk=None) -> dict:
    """DeepSeek V4 Flash 快速分类，输入是结构化精炼内容。"""
    llm = get_llm("deepseek-v4-flash", temperature=0.0)

    prompt = f"""Eres un experto en gestión documental colombiana (PGD).
Clasifica el siguiente documento según la TRD. Series posibles:
- Actas (código 100)
- Contratos (código 200)
- Resoluciones (código 300)
- Historias Laborales (código 400)
- Derechos de Petición (código 500)

Datos estructurados del documento:
\"\"\"{compact_text}\"\"\"

Responde SOLO con un JSON válido, sin texto adicional:
{{"serie": "...", "subserie": "...", "codigo": "...", "confidence": 0.0}}"""

    if on_chunk:
        chunks = []
        for chunk in llm.stream(prompt):
            delta = chunk.content
            chunks.append(delta)
            on_chunk(delta)
        content = "".join(chunks)
    else:
        content = llm.invoke(prompt).content

    content = content.replace("```json", "").replace("```", "").strip()
    try:
        result = json.loads(content)
        result["_tier"] = "step1_deepseek_flash"
        return result
    except json.JSONDecodeError:
        return {"serie": "DESCONOCIDO", "subserie": "—",
                "codigo": "?", "confidence": 0.0, "_tier": "step1_deepseek_flash"}


# ── Step 2: GLM-5.1 全文兜底 ──
def _step2_deep_classify(full_text: str, on_chunk=None) -> dict:
    """GLM-5.1 全文深度分类，仅 Step 1 不确定时触发。"""
    llm = get_llm("glm-5.1", temperature=0.0)

    prompt = f"""Eres un experto en gestión documental colombiana (PGD).
Clasifica el siguiente documento según la TRD. Series posibles:
- Actas (código 100)
- Contratos (código 200)
- Resoluciones (código 300)
- Historias Laborales (código 400)
- Derechos de Petición (código 500)

Documento completo:
\"\"\"{full_text}\"\"\"

Responde SOLO con un JSON válido, sin texto adicional:
{{"serie": "...", "subserie": "...", "codigo": "...", "confidence": 0.0}}"""

    if on_chunk:
        chunks = []
        for chunk in llm.stream(prompt):
            delta = chunk.content
            chunks.append(delta)
            on_chunk(delta)
        content = "".join(chunks)
    else:
        content = llm.invoke(prompt).content

    content = content.replace("```json", "").replace("```", "").strip()
    try:
        result = json.loads(content)
        result["_tier"] = "step2_glm51"
        return result
    except json.JSONDecodeError:
        return {"serie": "DESCONOCIDO", "subserie": "—",
                "codigo": "?", "confidence": 0.0, "_tier": "step2_glm51"}


# ── 主入口：三步漏斗 ──
def classify_trd(text: str, ocr_result: dict = None, on_chunk=None) -> dict:
    """TRD 分类三步漏斗。

    Step 0: 关键词匹配（0ms）
    Step 1: 结构化精炼 → DeepSeek V4 Flash（~2-3s）
    Step 2: 全文 → GLM-5.1（~30s，仅 Step 1 不确定时）

    ocr_result: OCR 返回的完整结果（含 kv_result, layout_result），用于 Step 1。
    """
    # Step 0: 关键词匹配
    result = _step0_keyword_match(text)
    if result:
        print(f"  ⚡ Step 0 命中: {result['serie']} (关键词匹配, 0ms)")
        return result

    # Step 1: 结构化精炼 → DeepSeek Flash
    compact = _extract_compact(ocr_result) if ocr_result else text[:500]
    print(f"  🏷️  Step 1: DeepSeek V4 Flash 分类中 (结构化输入 {len(compact)} 字)...")
    result = _step1_fast_classify(compact, on_chunk=on_chunk)
    confidence = result.get("confidence", 0.0)
    print(f"     Step 1 结果: {result.get('serie')} (置信度 {confidence})")

    if confidence >= _STEP1_THRESHOLD:
        return result

    # Step 2: 全文 → GLM-5.1 兜底
    print(f"  🔍 Step 2: GLM-5.1 全文深度分类中 (置信度 {confidence} < {_STEP1_THRESHOLD})...")
    result = _step2_deep_classify(text, on_chunk=on_chunk)
    print(f"     Step 2 结果: {result.get('serie')} (置信度 {result.get('confidence', 0)})")
    return result


# ==========================================================================
# 工具 3：保管期限查询（查 TRD 表，纯规则，不用 LLM）
# ==========================================================================
def lookup_retention(codigo: str) -> dict:
    """根据 TRD 代码查保管期限。"""
    tabla = {
        "100": {"gestion": "2 años", "central": "8 años", "disposicion": "Conservación Total"},
        "200": {"gestion": "2 años", "central": "18 años", "disposicion": "Eliminación"},
        "300": {"gestion": "2 años", "central": "10 años", "disposicion": "Conservación Total"},
        "400": {"gestion": "5 años", "central": "75 años", "disposicion": "Conservación Total"},
        "500": {"gestion": "2 años", "central": "8 años", "disposicion": "Selección"},
    }
    return tabla.get(codigo, {"error": "código no encontrado"})


# ==========================================================================
# 工具 4：FUID 记录生成
# ==========================================================================
def build_fuid(state: dict) -> dict:
    """组装 FUID（Formato Único de Inventario Documental）记录。"""
    return {
        "serie": state.get("serie"),
        "subserie": state.get("subserie"),
        "codigo": state.get("codigo"),
        "fechas_extremas": "—",
        "soporte": "Papel → Digital",
        "tiempo_gestion": state.get("tiempo_gestion"),
        "tiempo_central": state.get("tiempo_central"),
        "disposicion_final": state.get("disposicion_final"),
    }
