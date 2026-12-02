import json
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from dotenv import load_dotenv
from google import genai
from supabase import create_client


# -------------------------
# ENV / CLIENTS
# -------------------------
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_PRESENTATION_API_KEY = os.getenv("GEMINI_PRESENTATION_API_KEY") or GEMINI_API_KEY

if not (SUPABASE_URL and SUPABASE_KEY and GEMINI_API_KEY):
    raise RuntimeError(
        "Missing env vars. Ensure SUPABASE_URL, SUPABASE_KEY, GEMINI_API_KEY are set in .env"
    )

sb = create_client(SUPABASE_URL, SUPABASE_KEY)
client = genai.Client(api_key=GEMINI_API_KEY)
presentation_client = genai.Client(api_key=GEMINI_PRESENTATION_API_KEY)

EMBED_MODEL = "models/gemini-embedding-001"
CHAT_MODEL = "models/gemini-2.5-flash"
EMBED_DIM = 1536

STYLE_OPTIONS = {"example", "process", "technical", "code"}
TEACHING_STYLES = {"example", "process", "technical", "code"}
LAYOUT_TYPES = {"story", "interaction", "comparison", "concept", "conclusion", "code"}
FORBIDDEN_LATEX_PATTERNS = [
    r"\\documentclass\b",
    r"\\usepackage\b",
    r"\\begin\{document\}",
    r"\\end\{document\}",
    r"\\input\b",
    r"\\include\b",
    r"\\write18\b",
]
MAX_COMPILE_REPAIR_ATTEMPTS = 3
BASE_TEMPLATE_PATH = Path("templates/base_beamer_template.tex")
LEGACY_TEMPLATE_PATH = Path("templates/chinese_room_style_template.tex")
STOPWORDS = {"the", "a", "an", "of", "in", "on", "for", "and", "with", "to"}


# -------------------------
# TOKEN / WEEK PARSING
# -------------------------
COURSE_TOKEN_RE = re.compile(r"\b([A-Z]{3})\s?(\d{3})(E)?\b", re.IGNORECASE)
COURSE_TOKEN_EXTRA_RE = re.compile(r"\b([A-Z]{3})\s?(\d{3})([A-Z])\b", re.IGNORECASE)

ALIASES = {
    "COMP ORG": "BLG222",
    "COMPUTER ORGANIZATION": "BLG222",
    "COMPUTER ORGANISATION": "BLG222",
    "BILGISAYAR ORGANIZASYONU": "BLG222",
    "OPERATING SYSTEMS": "BLG312",
    "ISLETIM SISTEMLERI": "BLG312",
    "COMPUTER VISION": "BLG453",
    "BILGISAYARLA GORU": "BLG453",
}


def normalize_course_tokens(q: str) -> List[str]:
    q_up = q.upper()
    tokens: List[str] = []

    for match in COURSE_TOKEN_RE.finditer(q_up):
        prefix, num, is_e = match.group(1), match.group(2), match.group(3)
        base = f"{prefix}{num}"
        tokens.append(f"{base}E" if is_e else base)

    for match in COURSE_TOKEN_EXTRA_RE.finditer(q_up):
        prefix, num, suffix = match.group(1), match.group(2), match.group(3)
        tokens.append(f"{prefix}{num}{suffix}")

    seen = set()
    unique_tokens: List[str] = []
    for token in tokens:
        normalized = token.replace(" ", "")
        if normalized not in seen:
            seen.add(normalized)
            unique_tokens.append(normalized)
    return unique_tokens


def apply_aliases(q: str, tokens: List[str]) -> List[str]:
    q_up = q.upper()
    for alias, course_code in ALIASES.items():
        if alias in q_up:
            if course_code not in tokens:
                return [course_code] + tokens
            return [course_code] + [token for token in tokens if token != course_code]
    return tokens


def parse_week(q: str) -> Optional[int]:
    q_up = q.upper()
    match_1 = re.search(r"\b(?:HAFTA|WEEK)\s*(\d{1,2})\b", q_up)
    if match_1:
        return int(match_1.group(1))
    match_2 = re.search(r"\b(\d{1,2})\s*\.?\s*(?:HAFTA|WEEK)\b", q_up)
    if match_2:
        return int(match_2.group(1))
    return None


def pick_best_filter_token(tokens: List[str]) -> Optional[str]:
    if not tokens:
        return None
    base_like = [token for token in tokens if not token.endswith("E")]
    return base_like[0] if base_like else tokens[0]


# -------------------------
# EMBEDDING + RPC
# -------------------------
def embed_query(text: str) -> List[float]:
    response = client.models.embed_content(
        model=EMBED_MODEL,
        contents=[text],
        config={"output_dimensionality": EMBED_DIM},
    )
    return response.embeddings[0].values


def rpc_match(query_embedding: List[float], k: int, course_code_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    payload = {
        "query_embedding": query_embedding,
        "match_count": k,
        "course_code_filter": course_code_filter,
        "keyword_filter": None,
    }
    response = sb.rpc("match_course_chunks_smart", payload).execute()
    return response.data or []


# -------------------------
# COURSE SELECTION
# -------------------------
def rank_courses(chunks: List[Dict[str, Any]], top_n: int = 3) -> List[str]:
    weights = defaultdict(float)
    counts = defaultdict(int)
    for chunk in chunks:
        course_code = chunk.get("course_code")
        if not course_code:
            continue
        score = float(chunk.get("score", 0.0))
        weights[course_code] += score
        counts[course_code] += 1
    if not weights:
        return []
    ranked = sorted(weights.keys(), key=lambda key: (weights[key], counts[key]), reverse=True)
    return ranked[:top_n]


def keep_only_courses(chunks: List[Dict[str, Any]], allowed: List[str], per_course: int = 6) -> List[Dict[str, Any]]:
    filtered: List[Dict[str, Any]] = []
    for course_code in allowed:
        same_course = [chunk for chunk in chunks if chunk.get("course_code") == course_code]
        same_course.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
        filtered.extend(same_course[:per_course])
    filtered.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
    return filtered


# -------------------------
# CONTEXT
# -------------------------
def build_context(chunks: List[Dict[str, Any]]) -> str:
    parts = []
    for index, chunk in enumerate(chunks, 1):
        parts.append(
            f"[Chunk {index}] course={chunk.get('course_code')} idx={chunk.get('chunk_index')} "
            f"score={float(chunk.get('score', 0)):.3f}\n{chunk.get('chunk_text')}"
        )
    return "\n\n---\n\n".join(parts)


def print_retrieved(chunks: List[Dict[str, Any]]) -> None:
    print("\n--- RETRIEVED CHUNKS ---")
    if not chunks:
        print("(none)")
        return
    for index, chunk in enumerate(chunks, 1):
        print(
            f"{index}) score={float(chunk.get('score', 0)):.3f} "
            f"course={chunk.get('course_code')} "
            f"course_id={chunk.get('course_id')} "
            f"chunk_id={chunk.get('chunk_id')} "
            f"chunk_index={chunk.get('chunk_index')}"
        )


# -------------------------
# CLASSROOM PROFILE
# -------------------------
def build_classroom_profile() -> str:
    """Read the JSON reports and build a classroom cluster summary."""
    try:
        with open("report.json", "r", encoding="utf-8") as report_file:
            academic_data = json.load(report_file)
        with open("demographic_report.json", "r", encoding="utf-8") as demographic_file:
            demographic_data = json.load(demographic_file)

        lines = ["SINIFIN GENEL KUME (CLUSTER) ANALIZI:", ""]

        for academic_cluster in academic_data:
            cluster_id = academic_cluster["cluster_id"]
            demographic_cluster = next(
                (item for item in demographic_data if item["cluster_id"] == cluster_id),
                {},
            )

            lines.append(
                f"--- KUME {cluster_id} "
                f"(Sinifin %{academic_cluster.get('population_percentage', 0)}'i, "
                f"{academic_cluster.get('population')} ogrenci) ---"
            )
            lines.append(
                f"- Baskin Giris Yili: {demographic_cluster.get('dominant_entry_year', 'Bilinmiyor')}"
            )

            gender_distribution = demographic_cluster.get("gender_distribution", {})
            male_pct = gender_distribution.get("Erkek", {}).get("percentage", 0)
            female_pct = gender_distribution.get("Kadin", {}).get("percentage", 0)
            lines.append(f"- Cinsiyet Dagilimi: %{male_pct} Erkek, %{female_pct} Kadin")

            strengths = [item["course_name"] for item in academic_cluster.get("strengths", [])]
            weaknesses = [item["course_name"] for item in academic_cluster.get("weaknesses", [])]

            lines.append(f"- Guclu Yonler: {', '.join(strengths) if strengths else 'Belirgin degil'}")
            lines.append(f"- Zayif Yonler: {', '.join(weaknesses) if weaknesses else 'Belirgin degil'}")
            lines.append("")

        return "\n".join(lines).strip()
    except Exception as exc:
        return f"Sinif profili yuklenirken hata olustu: {exc}"


def load_academic_report(report_path: str = "report.json") -> List[Dict[str, Any]]:
    try:
        with open(report_path, "r", encoding="utf-8") as report_file:
            data = json.load(report_file)
        return data if isinstance(data, list) else []
    except Exception:
        return []


# -------------------------
# QA ANSWERING
# -------------------------
def ask_gemini(question: str, context: str, chosen_courses: List[str], classroom_profile: str) -> str:
    courses_line = ", ".join(chosen_courses) if chosen_courses else "(unknown)"

    prompt = f"""
Sen bir universite ogretim tasarimi ve ders planlama asistanisin.

Amac:
- Egitmene, dersi siniftaki farkli ogrenci profillerine gore nasil isleyecegi konusunda stratejik ve kapsayici tavsiyeler ver.
- Asagidaki 'Katalog Context', dersin resmi kurallarini ve planini icerir.
- Asagidaki 'Sinif Profili', bu dersi alan ogrencilerin ayrildigi akademik ve demografik kumeleri gosterir.
- Cevabin katalog veya ogrenci kumesi kopyasi olmasin; ikisini de analiz ederek uygulanabilir pedagojik oneriler uret.

Kurallar:
1) Katalog Context'te net gecen bilgileri ihlal etme.
2) Sinif Profili'ni analiz et, kumeler arasindaki zorlugu ve avantajlari fark et.
3) Egitmene, grup calismasi, materyal farklilastirma ve motivasyon icin somut oneriler ver.
4) Asla uydurma veri kullanma.
5) Gerekirse birden fazla ders arasinda kiyas yapabilirsin.
6) Zorlanilan derslerden baglantili beceri eksiklerini cikarip anlatim temposu ve pratik oneri ver.
7) Guclu olunan dersleri motivasyon icin referans goster.

Secilen ders(ler):
{courses_line}

Ogrenci Kumesi Profili:
{classroom_profile}

Soru:
{question}

Context:
{context}

Cevap dili: İngilizce.
Stil: net, ogretmen odakli, pedagojik acidan zengin ve pratik.
"""
    response = client.models.generate_content(model=CHAT_MODEL, contents=prompt)
    return response.text or ""


# -------------------------
# PRESENTATION HELPERS
# -------------------------
def text_style_inference(profile_text: str) -> Dict[str, Any]:
    text = profile_text.lower()
    style_keywords = {
        "example": [
            "example",
            "examples",
            "intuitive",
            "intuition",
            "real-life",
            "real life",
            "concrete",
            "analogy",
            "story",
            "simple wording",
        ],
        "process": [
            "step-by-step",
            "step by step",
            "sequence",
            "structured",
            "order",
            "workflow",
            "procedure",
            "logical order",
            "scaffold",
        ],
        "technical": [
            "formal",
            "definition",
            "definitions",
            "precision",
            "abstract",
            "abstraction",
            "proof",
            "theory",
            "theoretical",
            "conceptual",
        ],
        "code": [
            "code",
            "coding",
            "programming",
            "algorithm",
            "algorithms",
            "implementation",
            "pseudocode",
            "python",
            "debug",
        ],
    }

    scores = {style: 0 for style in style_keywords}
    for style, keywords in style_keywords.items():
        for keyword in keywords:
            scores[style] += text.count(keyword)

    top_reasons: List[str] = []
    if "algorithms" in text or "implementation" in text or "database" in text:
        scores["code"] += 1
        top_reasons.append("Detected algorithm / implementation signals, so code style was boosted.")
    if "mathematics" in text or "logic" in text or "signal" in text:
        scores["technical"] += 1
        top_reasons.append("Detected mathematics / logic signals, so technical style was boosted.")
    if "communication" in text or "writing" in text:
        scores["example"] += 1
        top_reasons.append("Detected communication / writing signals, so example style was boosted.")

    selected_style = max(scores, key=scores.get)
    if scores[selected_style] <= 0:
        selected_style = "process"

    style_summaries = {
        "example": "intuition-oriented / example-driven",
        "process": "step-by-step / procedural",
        "technical": "conceptual / theory-focused",
        "code": "implementation-oriented / algorithmic",
    }

    if not top_reasons:
        top_reasons.append("No dominant signal stood out, so the system fell back to a process style.")

    strongest_keywords: List[str] = []
    for keyword in style_keywords[selected_style]:
        if keyword in text:
            strongest_keywords.append(keyword)
        if len(strongest_keywords) >= 3:
            break
    if strongest_keywords:
        top_reasons.append(f"Strongest matching cues for {selected_style}: {', '.join(strongest_keywords)}.")

    return {
        "scores": scores,
        "normalized_percentages": {style: round((score / max(sum(scores.values()), 1)) * 100, 1) for style, score in scores.items()},
        "selected_style": selected_style,
        "secondary_style": None,
        "confidence": "low" if max(scores.values()) <= 1 else "medium",
        "teaching_blend": {style: round((score / max(sum(scores.values()), 1)) * 100, 1) for style, score in scores.items()},
        "top_reasons": top_reasons[:3],
        "profile_summary": style_summaries[selected_style],
        "cluster_summaries": [],
    }


def classify_course_to_style(course_code: str, course_name: str) -> Dict[str, float]:
    code = course_code.lower()
    name = course_name.lower()
    text = f"{code} {name}"
    scores = {"example": 0.0, "process": 0.0, "technical": 0.0, "code": 0.0}

    def add(example: float = 0.0, process: float = 0.0, technical: float = 0.0, code_score: float = 0.0) -> None:
        scores["example"] += example
        scores["process"] += process
        scores["technical"] += technical
        scores["code"] += code_score

    if "mat" in code or any(token in text for token in ["mathematics", "probability", "statistics"]):
        add(technical=3.0)
    if "fiz" in code or "physics" in text:
        add(technical=3.0)
        if "laboratory" in text or "lab" in text:
            add(process=1.0)
    if any(token in text for token in ["signal", "systems", "electronics"]):
        add(technical=2.5, process=1.5)
    if any(token in text for token in ["theorem", "logic", "theory", "formal"]):
        add(technical=3.0)
    if any(token in text for token in ["laboratory", "lab"]):
        add(process=3.0)
    if any(token in text for token in ["design", "project", "systems"]):
        add(process=2.0)
    if any(token in text for token in ["communication", "writing", "research paper", "res.paper"]):
        add(example=2.5, process=1.0)
    if "engineering design" in text:
        add(process=2.0, code_score=0.75)
    if any(token in text for token in ["programming", "coding", "software development"]):
        add(code_score=3.0)
    if "algorithms" in text or "algorithm" in text:
        add(code_score=2.0, technical=2.0)
    if "compiler" in text:
        add(code_score=2.0, technical=2.0)
    if "database" in text:
        add(code_score=1.25, process=1.0)
    if "microprocessor" in text:
        add(code_score=1.5, technical=1.5, process=1.0)
    if any(token in text for token in ["humanities", "research", "snt"]):
        add(example=2.0)

    return scores


def compute_class_style_profile(report_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    scores = {"example": 0.0, "process": 0.0, "technical": 0.0, "code": 0.0}
    dominant_strengths: Dict[str, float] = defaultdict(float)
    dominant_weaknesses: Dict[str, float] = defaultdict(float)
    cluster_summaries: List[str] = []
    total_population = sum(int(cluster.get("population", 0) or 0) for cluster in report_data)

    for cluster in report_data:
        cluster_id = cluster.get("cluster_id", "?")
        population = float(cluster.get("population", 0) or 0)
        population_percentage = cluster.get("population_percentage")
        if population_percentage is None:
            weight = (population / total_population) if total_population else 0.0
        else:
            weight = float(population_percentage) / 100.0

        cluster_top_strengths: List[str] = []
        for course in cluster.get("strengths", []):
            tendency = classify_course_to_style(course.get("course_code", ""), course.get("course_name", ""))
            magnitude = max(0.5, min(abs(float(course.get("difference", 0.0) or 0.0)), 2.5))
            for style, value in tendency.items():
                scores[style] += value * weight * magnitude
            cluster_top_strengths.append(course.get("course_name", "Unknown"))
            dominant_strengths[course.get("course_name", "Unknown")] += weight * magnitude

        for course in cluster.get("top_absolute", []):
            tendency = classify_course_to_style(course.get("course_code", ""), course.get("course_name", ""))
            for style, value in tendency.items():
                scores[style] += value * weight * 0.35
            dominant_strengths[course.get("course_name", "Unknown")] += weight * 0.35

        cluster_top_weaknesses: List[str] = []
        for course in cluster.get("weaknesses", []):
            tendency = classify_course_to_style(course.get("course_code", ""), course.get("course_name", ""))
            magnitude = max(0.25, min(abs(float(course.get("difference", 0.0) or 0.0)), 2.0)) * 0.45
            for style, value in tendency.items():
                scores[style] -= value * weight * magnitude
            cluster_top_weaknesses.append(course.get("course_name", "Unknown"))
            dominant_weaknesses[course.get("course_name", "Unknown")] += weight * magnitude

        cluster_summaries.append(
            f"Cluster {cluster_id} is {round(weight * 100, 1)}% of class; strengths: "
            f"{', '.join(cluster_top_strengths[:3]) if cluster_top_strengths else 'none'}; weaknesses: "
            f"{', '.join(cluster_top_weaknesses[:3]) if cluster_top_weaknesses else 'none'}."
        )

    for style in scores:
        scores[style] = max(0.0, round(scores[style], 3))

    total_score = sum(scores.values())
    normalized_percentages = {
        style: round((value / total_score) * 100, 1) if total_score else 0.0 for style, value in scores.items()
    }

    return {
        "scores": scores,
        "cluster_summaries": cluster_summaries,
        "dominant_strengths": [name for name, _ in sorted(dominant_strengths.items(), key=lambda item: item[1], reverse=True)[:5]],
        "dominant_weaknesses": [name for name, _ in sorted(dominant_weaknesses.items(), key=lambda item: item[1], reverse=True)[:5]],
        "normalized_percentages": normalized_percentages,
    }


def choose_harmonic_style(scores: Dict[str, float]) -> Dict[str, Any]:
    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_style, top_score = ordered[0]
    second_style, second_score = ordered[1]
    total_score = sum(scores.values())
    normalized_percentages = {
        style: round((value / total_score) * 100, 1) if total_score else 0.0 for style, value in scores.items()
    }

    if top_score < 1.0:
        return {
            "selected_style": "process",
            "secondary_style": None,
            "scores": scores,
            "normalized_percentages": normalized_percentages,
            "confidence": "low",
            "decision_reason": "All style signals are weak, so process is used as the safest default.",
            "teaching_blend": normalized_percentages,
        }

    selected_style = top_style
    secondary_style: Optional[str] = second_style
    decision_reason = f"{top_style} has the strongest overall weighted signal."

    if top_style == "code":
        if not (top_score >= 1.25 * max(second_score, 0.01) and normalized_percentages["code"] >= 35.0):
            selected_style = "technical" if scores["technical"] >= scores["process"] else "process"
            secondary_style = "code"
            decision_reason = "Code tendency exists, but it is not dominant enough to control the whole teaching style."
    elif top_style == "technical":
        if abs(scores["technical"] - scores["process"]) <= max(top_score * 0.15, 0.6):
            selected_style = "process"
            secondary_style = "technical"
            decision_reason = "Technical and process tendencies are close, so process is safer for a mixed classroom."
        elif scores["process"] >= top_score * 0.55:
            secondary_style = "process"
            decision_reason = "Technical is primary, but process support is also significant."
    elif top_style == "process":
        if scores["technical"] >= top_score * 0.6:
            secondary_style = "technical"
            decision_reason = "Process is primary, with meaningful technical support."
    elif top_style == "example":
        if scores["process"] >= top_score * 0.9 and normalized_percentages["example"] < 32.0:
            selected_style = "process"
            secondary_style = "example"
            decision_reason = "Example and process are close, but process is more reliable for broad classroom pacing."

    confidence = "high" if top_score >= second_score * 1.35 else "medium"
    return {
        "selected_style": selected_style,
        "secondary_style": secondary_style if secondary_style != selected_style else None,
        "scores": scores,
        "normalized_percentages": normalized_percentages,
        "confidence": confidence,
        "decision_reason": decision_reason,
        "teaching_blend": normalized_percentages,
    }


def explain_style_inference(
    profile_text: str,
    report_data: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if report_data:
        class_profile = compute_class_style_profile(report_data)
        harmonic_decision = choose_harmonic_style(class_profile["scores"])
        top_reasons = [harmonic_decision["decision_reason"]]
        top_reasons.extend(class_profile["cluster_summaries"][:3])
        if harmonic_decision["selected_style"] != "code" and harmonic_decision["teaching_blend"].get("code", 0.0) >= 15.0:
            top_reasons.append("Code tendency exists, but it is not dominant enough to make the whole presentation code-style.")

        return {
            "scores": class_profile["scores"],
            "normalized_percentages": harmonic_decision["normalized_percentages"],
            "selected_style": harmonic_decision["selected_style"],
            "secondary_style": harmonic_decision["secondary_style"],
            "confidence": harmonic_decision["confidence"],
            "teaching_blend": harmonic_decision["teaching_blend"],
            "top_reasons": top_reasons[:4],
            "profile_summary": harmonic_decision["decision_reason"],
            "cluster_summaries": class_profile["cluster_summaries"],
            "dominant_strengths": class_profile["dominant_strengths"],
            "dominant_weaknesses": class_profile["dominant_weaknesses"],
        }

    return text_style_inference(profile_text)


def infer_presentation_style(
    profile_text: str,
    explicit_style: Optional[str] = None,
    report_data: Optional[List[Dict[str, Any]]] = None,
) -> str:
    if explicit_style:
        normalized_style = explicit_style.strip().lower()
        if normalized_style not in STYLE_OPTIONS:
            raise ValueError(f"Invalid preferred_style: {explicit_style}. Use one of {sorted(STYLE_OPTIONS)}.")
        return normalized_style
    return str(explain_style_inference(profile_text, report_data)["selected_style"])


def profile_prompt_guidance(profile_text: str, style: str) -> str:
    text = profile_text.lower()
    guidance: List[str] = []

    if any(token in text for token in ["weak", "zayif", "struggle", "difficult", "hard", "abstraction"]):
        guidance.append("Use simpler wording, stronger intuition, and at least one concrete motivating example.")
    if any(token in text for token in ["algorithm", "algorithms", "coding", "implementation", "programming"]):
        guidance.append("The audience can tolerate structured reasoning and implementation-oriented framing.")
    if any(token in text for token in ["formal", "theory", "proof", "mathematics", "conceptual"]):
        guidance.append("The audience can handle moderate theoretical precision if definitions stay concise.")
    if "communication" in text or "writing" in text:
        guidance.append("Keep titles crisp and slides visually balanced rather than symbol-heavy.")

    style_guidance = {
        "example": "Favor intuition-first teaching with relatable examples and light formalism.",
        "process": "Favor ordered progression where each slide advances the learner one step further.",
        "technical": "Favor conceptual precision, compact definitions, and careful terminology.",
        "code": "Favor simple pseudocode or Python-like snippets that illuminate the idea without overwhelming the slide.",
    }
    guidance.insert(0, style_guidance[style])

    return "\n".join(f"- {item}" for item in guidance)


def build_slide_json_prompt(
    topic: str,
    style: str,
    slide_count: int,
    profile_text: str,
    rag_context: str,
    chosen_courses: List[str],
    style_explanation: Optional[Dict[str, Any]] = None,
) -> str:
    normalized_style = style
    clamped_slide_count = min(max(slide_count, 6), 8)
    topic_keywords = [token for token in re.findall(r"[A-Za-z0-9]+", topic) if token]
    topic_keywords_text = ", ".join(topic_keywords) if topic_keywords else topic
    chosen_courses_text = ", ".join(chosen_courses) if chosen_courses else "(none)"
    rag_context_text = rag_context or "No RAG context was found. Use only general knowledge and avoid course-specific claims."
    style_explanation = style_explanation or {}
    secondary_style = style_explanation.get("secondary_style") or "(none)"
    teaching_blend = style_explanation.get("teaching_blend", {})
    blend_text = "\n".join(
        f"- {style_name}: {teaching_blend.get(style_name, 0)}%"
        for style_name in ("example", "process", "technical", "code")
    )

    style_requirements = {
        "example": [
            "Lead with intuition before formal details.",
            "Include at least two concrete examples or analogies.",
            "Keep notation light and explain symbols immediately when used.",
            "At least one slide must use layout_type 'story'.",
        ],
        "process": [
            "Present the idea as a sequence of steps, decisions, or transformations.",
            "Use progression slides that build from setup to mechanism to takeaway.",
            "Make dependencies between ideas explicit.",
            "Slide titles should show progression when possible.",
        ],
        "technical": [
            "Include concise formal definitions and key conceptual distinctions.",
            "Preserve rigor, but avoid dense theorem-proof formatting.",
            "Use compact notation only when it clarifies the concept.",
            "At least two slides should use layout_type 'concept'.",
        ],
        "code": [
            "Use pseudocode or simple Python-like snippets on at most 2 slides.",
            "Keep code readable, short, and directly tied to the concept.",
            "Show how the idea would be processed algorithmically without overloading details.",
            "At least one slide must use layout_type 'code'.",
        ],
    }

    slide_structure = {
        "example": [
            "Title slide with topic and one-line framing",
            "Motivating scenario or analogy",
            "Core concept explained with a simple example",
            "Why the phenomenon matters",
            "A second example, contrast, or failure case",
            "Compact takeaway slide",
        ],
        "process": [
            "Title slide with learning objective",
            "Setup slide: assumptions or ingredients",
            "Step-by-step mechanism",
            "How the process leads to the key result",
            "Common misunderstanding or edge case",
            "Summary and practical takeaway",
        ],
        "technical": [
            "Title slide with formal framing",
            "Definitions and assumptions",
            "Core statement or structure of the idea",
            "Why the result holds or where the limitation appears",
            "Implication or comparison",
            "Summary of key concepts",
        ],
        "code": [
            "Title slide with implementation-oriented framing",
            "Problem setup and data representation",
            "Pseudocode sketch",
            "Worked-through example of the logic",
            "Limitations or edge case slide",
            "Summary and implementation takeaway",
        ],
    }

    requirements_text = "\n".join(f"- {item}" for item in style_requirements[normalized_style])
    structure_text = "\n".join(f"- {item}" for item in slide_structure[normalized_style])
    profile_guidance = profile_prompt_guidance(profile_text, normalized_style)

    return f"""You are an expert educator and presentation designer.
Generate slide content for a fixed LaTeX Beamer template about "{topic}".

ROLE
- Act like an academic instructor who also cares about clean presentation design.

GOAL
- Explain "{topic}" in a way that best fits this learner profile.
- Preferred teaching style: {normalized_style}.

LEARNER PROFILE SIGNALS
{profile_guidance}

RAG CONTEXT INPUT
- Chosen courses from retrieval: {chosen_courses_text}
- Retrieved context:
{rag_context_text}

OUTPUT FORMAT
- Return only valid JSON parseable by Python json.loads().
- Do not use markdown fences.
- Do not add commentary before or after the JSON.
- The JSON must match this schema:
{{
  "title": "string",
  "subtitle": "string",
  "author": "string",
  "slides": [
    {{
      "title": "string",
      "layout_type": "story|interaction|comparison|concept|conclusion|code",
      "body_latex_lines": ["LaTeX line 1", "LaTeX line 2"]
    }}
  ]
}}

TEACHING STYLE vs SLIDE LAYOUT
- Preferred teaching style is: {normalized_style}
- Do NOT put the teaching style directly into layout_type unless it is "code".
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code
- For process-style presentations, use layout_type "interaction" or "concept", not "process".
- For technical-style presentations, use layout_type "concept" or "comparison", not "technical".
- For example-style presentations, use layout_type "story" or "interaction", not "example".

CRITICAL JSON STRING RULES
- body_latex_lines must be valid JSON strings.
- Never use unescaped double quotes inside body_latex_lines.
- If quotes are needed inside LaTeX or pseudocode, use single quotes instead.
- Do not use raw multiline strings.
- Every LaTeX line must be one separate JSON string.
- Escape every LaTeX backslash as double backslash.

STRICT LATEX RULES
- Generate exactly {clamped_slide_count} slides in the "slides" array. The title page is handled by the template and must not be included in the array.
- body_latex_lines must be an array of strings. Each string is one LaTeX line valid inside a Beamer frame.
- body_latex_lines may use center, columns, block, alertblock, tikzpicture, itemize, enumerate, equations, and short displayed math.
- body_latex_lines must NOT include \\documentclass, \\usepackage, \\begin{{document}}, \\end{{document}}, \\input, \\include, or \\write18.
- Do not include \\begin{{frame}} or \\end{{frame}} in body_latex_lines.
- Keep slides balanced, visually clean, and not text-heavy.
- Use short bullet points instead of long paragraphs.
- Keep code snippets short and readable.
- Keep math light and compile-safe.
- Ensure the last slide is a conclusion slide with a crisp summary.

TOPIC DOMINANCE RULE
- The entire presentation MUST be about the exact topic: "{topic}".
- Every slide must directly explain, apply, define, compare, or summarize "{topic}".
- Do not reuse examples, metaphors, or narratives from previous prompts or templates.
- The Beamer template is only a visual shell; it does not define the content.
- Do not use Chinese Room, call center, or philosophy-of-mind examples unless the user topic explicitly asks for them.
- If the topic changes, the whole content must change.
- Slide titles must clearly reflect the topic.
- If the topic is algorithmic, do NOT use philosophical analogies.
- If the topic is social choice theory, do NOT use AI analogies.

RAG CONTEXT RULE
- If RAG context is provided, use it as the main factual source.
- Do not contradict it.
- If the context is insufficient, say nothing about unavailable details and explain only general conceptual material.
- Do not fabricate course-specific policies, weeks, or requirements.

CLASS TEACHING BLEND
- Primary selected style: {normalized_style}
- Secondary style: {secondary_style}
- Style tendency percentages:
{blend_text}
- Follow the primary selected style as the main structure.
- Include secondary style elements naturally when helpful.
- Do not make the whole presentation code-heavy unless selected_style is code.
- If code tendency is moderate, include at most one pseudocode slide.
- If technical tendency is moderate/high, include concise definitions.
- If example tendency is moderate/high, include one concrete example or analogy.
- If process tendency is moderate/high, organize slides as a progression.

ANTI-TEMPLATE BIAS RULE
- The template only defines layout and style.
- Do NOT reuse content or narrative from the template example.
- Treat the template as empty structure.

CONTENT VALIDATION RULE
- Each slide must contain at least one keyword from the topic.
- Topic keywords to reuse across slides when relevant: {topic_keywords_text}.
- If topic is "Condorcet theorem", slides must mention "Condorcet", "pairwise comparison", "majority", or closely related terms.

DIVERSITY RULE
- Do not repeat the same explanation pattern on every slide.
- Each slide must introduce a new concept, step, example, contrast, implication, or takeaway.
- Avoid repetitive wording in slide titles.

STYLE-SPECIFIC REQUIREMENTS
{requirements_text}

SUGGESTED SLIDE STRUCTURE
{structure_text}
"""


def clean_json_output(raw_text: str) -> str:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end >= start:
        cleaned = cleaned[start : end + 1]
    return cleaned.strip()


def sanitize_json_string_array(raw_text: str, array_start_index: int) -> Tuple[str, int]:
    result: List[str] = ["["]
    index = array_start_index + 1
    length = len(raw_text)
    in_string = False
    escaping = False

    while index < length:
        char = raw_text[index]

        if in_string:
            if escaping:
                result.append(char)
                escaping = False
            elif char == "\\":
                result.append(char)
                escaping = True
            elif char == '"':
                lookahead = index + 1
                while lookahead < length and raw_text[lookahead].isspace():
                    lookahead += 1
                if lookahead < length and raw_text[lookahead] not in {",", "]"}:
                    result.append(r"\"")
                else:
                    result.append(char)
                    in_string = False
            else:
                result.append(char)
        else:
            result.append(char)
            if char == '"':
                in_string = True
            elif char == "]":
                return "".join(result), index + 1

        index += 1

    return "".join(result), index


def sanitize_llm_json(raw_text: str) -> str:
    result: List[str] = []
    index = 0
    length = len(raw_text)
    key_pattern = '"body_latex_lines"'

    while index < length:
        if raw_text.startswith(key_pattern, index):
            result.append(key_pattern)
            index += len(key_pattern)

            while index < length and raw_text[index].isspace():
                result.append(raw_text[index])
                index += 1
            if index < length and raw_text[index] == ":":
                result.append(":")
                index += 1
            while index < length and raw_text[index].isspace():
                result.append(raw_text[index])
                index += 1
            if index < length and raw_text[index] == "[":
                sanitized_array, new_index = sanitize_json_string_array(raw_text, index)
                result.append(sanitized_array)
                index = new_index
                continue
        result.append(raw_text[index])
        index += 1

    return "".join(result)


def sanitize_almost_json_response(raw_text: str) -> str:
    sanitized = raw_text.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", sanitized)
    sanitized = re.sub(r",(\s*[\]}])", r"\1", sanitized)
    return sanitize_llm_json(sanitized)


def latex_escape_text(value: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in value)


def save_text_file(content: str, path: str) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")


def save_json_file(payload: Dict[str, Any], path: Path) -> None:
    save_text_file(json.dumps(payload, ensure_ascii=False, indent=2), str(path))


def sanitize_filename(value: str, fallback: str = "presentation") -> str:
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip().lower()).strip("._")
    return sanitized or fallback


def resolve_template_path() -> Path:
    if BASE_TEMPLATE_PATH.exists():
        return BASE_TEMPLATE_PATH
    return LEGACY_TEMPLATE_PATH


def meaningful_topic_keywords(topic: str) -> List[str]:
    words = [word.lower() for word in re.findall(r"[A-Za-z0-9]+", topic)]
    keywords = [word for word in words if word not in STOPWORDS and len(word) > 1]
    return keywords or words


def retrieve_context_for_presentation(topic: str) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    tokens = apply_aliases(topic, normalize_course_tokens(topic))
    week_no = parse_week(topic)
    filter_token = pick_best_filter_token(tokens)

    enriched_topic = topic
    if tokens:
        enriched_topic += "\nCourse tokens: " + ", ".join(tokens)
    if week_no is not None:
        enriched_topic += f"\nWEEKLY_COURSE_PLAN week: {week_no}\nweek: {week_no}\nHafta {week_no}"

    topic_embedding = embed_query(enriched_topic)
    chosen_courses: List[str] = []

    if filter_token:
        chunks = rpc_match(topic_embedding, k=18, course_code_filter=filter_token)
        if not chunks and len(tokens) >= 2:
            chunks = rpc_match(topic_embedding, k=18, course_code_filter=tokens[1])
        chosen_courses = rank_courses(chunks, top_n=1) if chunks else []
    else:
        broad_chunks = rpc_match(topic_embedding, k=16, course_code_filter=None)
        top_courses = rank_courses(broad_chunks, top_n=3)
        refined_chunks: List[Dict[str, Any]] = []
        for course_code in top_courses:
            refined_chunks.extend(rpc_match(topic_embedding, k=14, course_code_filter=course_code))
        chunks = keep_only_courses(refined_chunks, top_courses, per_course=6)
        chosen_courses = top_courses

    chunks.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
    return build_context(chunks), chosen_courses, chunks


def validate_body_latex(body_latex: str) -> str:
    cleaned = body_latex.strip()
    if not cleaned:
        raise ValueError("Slide body_latex cannot be empty.")

    for pattern in FORBIDDEN_LATEX_PATTERNS:
        if re.search(pattern, cleaned, flags=re.IGNORECASE):
            raise ValueError(f"Forbidden LaTeX command detected in slide body: {pattern}")

    if re.search(r"\\begin\{frame\}|\\end\{frame\}", cleaned, flags=re.IGNORECASE):
        raise ValueError("Slide body_latex must not include frame environments.")

    return cleaned


def validate_body_latex_lines(body_latex_lines: Any) -> str:
    if not isinstance(body_latex_lines, list) or not body_latex_lines:
        raise ValueError("Slide body_latex_lines must be a non-empty list of strings.")

    validated_lines: List[str] = []
    for line in body_latex_lines:
        if not isinstance(line, str):
            raise ValueError("Each item in body_latex_lines must be a string.")
        validated_lines.append(line)

    return validate_body_latex("\n".join(validated_lines))


def normalize_layout_type(
    layout_type: str,
    selected_style: Optional[str] = None,
    slide_index: Optional[int] = None,
    total_slides: Optional[int] = None,
) -> str:
    normalized_input = layout_type.strip().lower()

    if slide_index is not None and total_slides is not None and slide_index == total_slides:
        return "conclusion"

    direct_map = {
        "process": "interaction",
        "step": "interaction",
        "workflow": "interaction",
        "sequence": "interaction",
        "technical": "concept",
        "definition": "concept",
        "formal": "concept",
        "example": "story",
        "analogy": "story",
        "storytelling": "story",
        "summary": "conclusion",
        "takeaway": "conclusion",
        "final": "conclusion",
        "implementation": "code",
        "pseudocode": "code",
        "algorithm": "code",
    }
    if normalized_input in LAYOUT_TYPES:
        return normalized_input
    if normalized_input in direct_map:
        return direct_map[normalized_input]

    if selected_style == "example":
        return "story"
    if selected_style == "process":
        return "interaction"
    if selected_style == "technical":
        return "concept"
    if selected_style == "code":
        return "code"
    return "concept"


def validate_slide_payload(
    slide_json: Dict[str, Any],
    expected_slide_count: int,
    selected_style: Optional[str] = None,
) -> Dict[str, Any]:
    if not isinstance(slide_json, dict):
        raise ValueError("Top-level JSON payload must be an object.")

    required_top_level = {"title", "subtitle", "author", "slides"}
    missing = required_top_level - set(slide_json.keys())
    if missing:
        raise ValueError(f"Missing required JSON keys: {sorted(missing)}")

    slides = slide_json.get("slides")
    if not isinstance(slides, list):
        raise ValueError("'slides' must be a list.")
    if len(slides) != expected_slide_count:
        raise ValueError(f"Expected {expected_slide_count} slides, received {len(slides)}.")

    normalized_slides: List[Dict[str, Any]] = []
    for index, slide in enumerate(slides, 1):
        if not isinstance(slide, dict):
            raise ValueError(f"Slide {index} must be an object.")

        for key in ("title", "layout_type", "body_latex_lines"):
            if key not in slide:
                raise ValueError(f"Slide {index} is missing '{key}'.")

        title = str(slide["title"]).strip()
        original_layout_type = str(slide["layout_type"]).strip()
        layout_type = normalize_layout_type(
            original_layout_type,
            selected_style=selected_style,
            slide_index=index,
            total_slides=len(slides),
        )
        body_latex = validate_body_latex_lines(slide["body_latex_lines"])

        if not title:
            raise ValueError(f"Slide {index} title cannot be empty.")
        if layout_type not in LAYOUT_TYPES:
            raise ValueError(
                f"Slide {index} has invalid layout_type '{layout_type}'. "
                f"Allowed values: {sorted(LAYOUT_TYPES)}."
            )

        normalized_slides.append(
            {
                "title": title,
                "original_layout_type": original_layout_type,
                "layout_type": layout_type,
                "body_latex": body_latex,
                "body_latex_lines": [str(line) for line in slide["body_latex_lines"]],
            }
        )

    return {
        "title": str(slide_json["title"]).strip() or "Untitled Presentation",
        "subtitle": str(slide_json["subtitle"]).strip(),
        "author": str(slide_json["author"]).strip() or "Generated by Gemini",
        "slides": normalized_slides,
    }


def validate_topic_relevance(slide_json: Dict[str, Any], topic: str) -> None:
    keywords = meaningful_topic_keywords(topic)
    if not keywords:
        return

    title_text = f"{slide_json.get('title', '')} {slide_json.get('subtitle', '')}".lower()
    if not any(keyword in title_text for keyword in keywords):
        raise ValueError("Presentation title/subtitle is not clearly aligned with the topic.")

    matching_slides = 0
    for slide in slide_json["slides"]:
        haystack = f"{slide['title']} {slide['body_latex']}".lower()
        if any(keyword in haystack for keyword in keywords):
            matching_slides += 1

    required_matches = max(1, len(slide_json["slides"]) // 2)
    if matching_slides < required_matches:
        raise ValueError(
            f"Only {matching_slides} slides clearly mention the topic keywords; at least {required_matches} are required."
        )


def required_layouts_for_style(style: str) -> List[str]:
    mapping = {
        "example": ["story", "concept", "conclusion"],
        "process": ["conclusion"],
        "technical": ["concept", "comparison", "conclusion"],
        "code": ["code", "concept", "conclusion"],
    }
    return mapping.get(style, ["conclusion"])


def validate_layout_distribution(slide_json: Dict[str, Any], selected_style: str) -> None:
    layout_counts: Dict[str, int] = defaultdict(int)
    for slide in slide_json["slides"]:
        layout_counts[slide["layout_type"]] += 1

    required_layouts = required_layouts_for_style(selected_style)
    missing = [layout for layout in required_layouts if layout_counts.get(layout, 0) == 0]
    if selected_style == "process" and not (layout_counts.get("interaction", 0) or layout_counts.get("concept", 0)):
        missing.append("interaction-or-concept")
    if selected_style == "technical" and layout_counts.get("concept", 0) < 2:
        missing.append("second-concept")
    if missing:
        raise ValueError(f"Missing required layout coverage for style '{selected_style}': {missing}")

    max_allowed = max(1, int(len(slide_json["slides"]) * 0.6))
    for layout_type, count in layout_counts.items():
        if count > max_allowed:
            raise ValueError(f"Layout type '{layout_type}' dominates too many slides ({count}/{len(slide_json['slides'])}).")


def validate_slide_density(slide_json: Dict[str, Any], selected_style: str) -> List[str]:
    warnings: List[str] = []

    for index, slide in enumerate(slide_json["slides"], 1):
        lines = slide["body_latex_lines"]
        is_code_heavy = slide["layout_type"] == "code" or any("\\begin{verbatim}" in line for line in lines)
        max_lines = 28 if selected_style == "code" and is_code_heavy else 22
        item_lines = sum(1 for line in lines if "\\item" in line)
        block_count = sum(line.count("\\begin{block}") + line.count("\\begin{alertblock}") for line in lines)
        tikz_count = sum(line.count("\\begin{tikzpicture}") for line in lines)
        longest_line = max((len(line) for line in lines), default=0)

        if len(lines) > max_lines:
            warnings.append(f"Slide {index} has {len(lines)} lines; max is {max_lines}.")
        if item_lines > 8:
            warnings.append(f"Slide {index} has {item_lines} item lines; max is 8.")
        if block_count > 2:
            warnings.append(f"Slide {index} has {block_count} blocks; max is 2.")
        if tikz_count > 1:
            warnings.append(f"Slide {index} has more than one tikzpicture.")
        if longest_line > 220:
            warnings.append(f"Slide {index} has a line longer than 220 characters.")

    return warnings


def validate_latex_structure(slide_json: Dict[str, Any]) -> None:
    environment_pairs = [
        ("itemize", "itemize"),
        ("enumerate", "enumerate"),
        ("block", "block"),
        ("alertblock", "alertblock"),
        ("columns", "columns"),
        ("tikzpicture", "tikzpicture"),
    ]

    for index, slide in enumerate(slide_json["slides"], 1):
        body = slide["body_latex"]
        for begin_name, end_name in environment_pairs:
            begin_count = body.count(f"\\begin{{{begin_name}}}")
            end_count = body.count(f"\\end{{{end_name}}}")
            if begin_count != end_count:
                raise ValueError(f"Slide {index} has mismatched {begin_name} environment counts.")

        brace_text = re.sub(r"\\[{}]", "", body)
        if brace_text.count("{") != brace_text.count("}"):
            raise ValueError(f"Slide {index} has unbalanced braces.")

        if len(re.findall(r"(?<!\\)\$", body)) % 2 != 0:
            raise ValueError(f"Slide {index} has unbalanced math delimiters.")


def call_json_repair_model(instructions: str, output_path: Path) -> str:
    response = presentation_client.models.generate_content(model=CHAT_MODEL, contents=instructions)
    raw_text = response.text or ""
    save_text_file(raw_text, str(output_path))
    cleaned = clean_json_output(raw_text)
    if not cleaned:
        raise RuntimeError("Gemini repair returned empty output.")
    return sanitize_almost_json_response(cleaned)


def repair_slide_json_parse(raw_response_text: str, original_prompt: str, parse_error: str, output_path: Path) -> str:
    repair_prompt = f"""You are fixing malformed JSON for a slide-generation pipeline.

ORIGINAL TASK
{original_prompt}

RAW RESPONSE
{raw_response_text}

PARSE ERROR
{parse_error}

REPAIR INSTRUCTIONS
- Return only valid JSON.
- Do not add markdown fences or commentary.
- Preserve the original content and structure as much as possible.
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code.
- Do not use teaching styles like process, technical, or example as layout_type values.
- The top-level schema must be:
{{
  "title": "string",
  "subtitle": "string",
  "author": "string",
  "slides": [
    {{
      "title": "string",
      "layout_type": "story|interaction|comparison|concept|conclusion|code",
      "body_latex_lines": ["LaTeX line 1", "LaTeX line 2"]
    }}
  ]
}}
"""
    return call_json_repair_model(repair_prompt, output_path)


def repair_topic_alignment_with_gemini(
    original_prompt: str,
    slide_json: Dict[str, Any],
    topic: str,
    validation_error: str,
    output_path: Path,
    selected_style: Optional[str] = None,
) -> Dict[str, Any]:
    prompt = f"""Rewrite this slide JSON to improve topic alignment while preserving the schema and slide count.

TOPIC
{topic}

VALIDATION ERROR
{validation_error}

ORIGINAL PROMPT
{original_prompt}

CURRENT JSON
{json.dumps(slide_json, ensure_ascii=False, indent=2)}

LAYOUT RULE
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code.
- Do not use teaching styles like process, technical, or example as layout_type values.
"""
    repaired = json.loads(call_json_repair_model(prompt, output_path))
    return validate_slide_payload(repaired, expected_slide_count=len(slide_json["slides"]), selected_style=selected_style)


def repair_layout_distribution_with_gemini(
    original_prompt: str,
    slide_json: Dict[str, Any],
    selected_style: str,
    validation_error: str,
    output_path: Path,
) -> Dict[str, Any]:
    prompt = f"""Rewrite this slide JSON to improve layout distribution while preserving topic, schema, and slide count.

STYLE
{selected_style}

VALIDATION ERROR
{validation_error}

CURRENT JSON
{json.dumps(slide_json, ensure_ascii=False, indent=2)}

Require the corrected JSON to use these layout types appropriately: {required_layouts_for_style(selected_style)}.
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code.
- Do not use teaching styles like process, technical, or example as layout_type values.
"""
    repaired = json.loads(call_json_repair_model(prompt, output_path))
    return validate_slide_payload(repaired, expected_slide_count=len(slide_json["slides"]), selected_style=selected_style)


def repair_density_with_gemini(
    original_prompt: str,
    slide_json: Dict[str, Any],
    selected_style: str,
    warnings: List[str],
    output_path: Path,
) -> Dict[str, Any]:
    prompt = f"""Rewrite this slide JSON to reduce slide density while preserving topic, schema, style intent, and slide count.

STYLE
{selected_style}

DENSITY WARNINGS
{json.dumps(warnings, ensure_ascii=False, indent=2)}

CURRENT JSON
{json.dumps(slide_json, ensure_ascii=False, indent=2)}

LAYOUT RULE
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code.
- Do not use teaching styles like process, technical, or example as layout_type values.
"""
    repaired = json.loads(call_json_repair_model(prompt, output_path))
    return validate_slide_payload(repaired, expected_slide_count=len(slide_json["slides"]), selected_style=selected_style)


def repair_latex_structure_with_gemini(
    original_prompt: str,
    slide_json: Dict[str, Any],
    validation_error: str,
    output_path: Path,
    selected_style: Optional[str] = None,
) -> Dict[str, Any]:
    prompt = f"""Fix the LaTeX structure in this slide JSON while preserving topic, schema, and slide count.

VALIDATION ERROR
{validation_error}

CURRENT JSON
{json.dumps(slide_json, ensure_ascii=False, indent=2)}

LAYOUT RULE
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code.
- Do not use teaching styles like process, technical, or example as layout_type values.
"""
    repaired = json.loads(call_json_repair_model(prompt, output_path))
    return validate_slide_payload(repaired, expected_slide_count=len(slide_json["slides"]), selected_style=selected_style)


def repair_latex_with_gemini(
    original_prompt: str,
    slide_json: Dict[str, Any],
    compile_log: str,
    output_path: Path,
    selected_style: Optional[str] = None,
) -> Dict[str, Any]:
    repair_prompt = f"""You are fixing slide bodies for a LaTeX Beamer presentation so the final template-based document compiles successfully.

ORIGINAL TASK
{original_prompt}

CURRENT JSON
{json.dumps(slide_json, ensure_ascii=False, indent=2)}

COMPILE LOG
{compile_log}

REPAIR INSTRUCTIONS
- Return only valid JSON with the same top-level schema and the same number of slides.
- Keep title, subtitle, author, and slide titles consistent unless the compile issue requires a small wording change.
- Focus on repairing body_latex_lines only.
- body_latex_lines must remain valid inside a Beamer frame only.
- layout_type must be one of: story, interaction, comparison, concept, conclusion, code.
- Do not use teaching styles like process, technical, or example as layout_type values.
- Do not include \\documentclass, \\usepackage, \\begin{{document}}, \\end{{document}}, \\input, \\include, \\write18, \\begin{{frame}}, or \\end{{frame}}.
- Do not add markdown fences or commentary.
"""
    repaired = json.loads(call_json_repair_model(repair_prompt, output_path))
    return validate_slide_payload(repaired, expected_slide_count=len(slide_json["slides"]), selected_style=selected_style)


def generate_slide_json(
    topic: str,
    style: str,
    slide_count: int,
    profile_text: str,
    rag_context: str,
    chosen_courses: List[str],
    style_explanation: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str]:
    prompt = build_slide_json_prompt(
        topic,
        style,
        slide_count,
        profile_text,
        rag_context,
        chosen_courses,
        style_explanation=style_explanation,
    )
    response = presentation_client.models.generate_content(model=CHAT_MODEL, contents=prompt)
    raw_json = response.text or ""
    if not raw_json.strip():
        raise RuntimeError("Gemini returned empty JSON output.")
    return prompt, raw_json


def parse_json_with_repair(
    raw_text: str,
    original_prompt: str,
    expected_slide_count: int,
    output_paths: Dict[str, Path],
    selected_style: Optional[str] = None,
) -> Dict[str, Any]:
    cleaned_response = clean_json_output(raw_text)
    cleaned_response = sanitize_almost_json_response(cleaned_response)
    save_text_file(cleaned_response, str(output_paths["cleaned_response"]))

    try:
        parsed = json.loads(cleaned_response)
    except json.JSONDecodeError as exc:
        repaired_raw = repair_slide_json_parse(raw_text, original_prompt, str(exc), output_paths["repaired_raw_response"])
        repaired_cleaned = sanitize_almost_json_response(clean_json_output(repaired_raw))
        save_text_file(repaired_cleaned, str(output_paths["repaired_cleaned_response"]))
        try:
            parsed = json.loads(repaired_cleaned)
        except json.JSONDecodeError as repaired_exc:
            save_text_file(f"{type(repaired_exc).__name__}: {repaired_exc}\n", str(output_paths["repaired_parse_error"]))
            raise RuntimeError("Gemini returned invalid JSON, and the repaired JSON also failed to parse.") from repaired_exc

    return validate_slide_payload(parsed, expected_slide_count=expected_slide_count, selected_style=selected_style)


def body_contains_complex_layout(body: str) -> bool:
    return any(token in body for token in ("\\begin{block}", "\\begin{alertblock}", "\\begin{columns}", "\\begin{tikzpicture}"))


def render_basic_frame(slide: Dict[str, Any], frame_options: str = "") -> str:
    frame_suffix = frame_options if frame_options else ""
    return (
        f"\\begin{{frame}}{frame_suffix}{{{latex_escape_text(slide['title'])}}}\n"
        f"{slide['body_latex']}\n"
        f"\\end{{frame}}"
    )


def render_story_frame(slide: Dict[str, Any]) -> str:
    body = slide["body_latex"]
    if body_contains_complex_layout(body):
        body = "\\textit{Narrative framing.}\n\n" + body
    else:
        body = "\\begin{block}{Narrative / Intuition}\n" + body + "\n\\end{block}"
    rendered = dict(slide)
    rendered["body_latex"] = body
    return render_basic_frame(rendered)


def render_interaction_frame(slide: Dict[str, Any]) -> str:
    body = slide["body_latex"]
    if "\\begin{alertblock}" in body:
        body += "\n\n\\small\\textit{Pause and test the idea on your own example.}"
    else:
        body = "\\begin{alertblock}{Think About This}\nPause and test the key idea before moving on.\n\\end{alertblock}\n\n" + body
    rendered = dict(slide)
    rendered["body_latex"] = body
    return render_basic_frame(rendered)


def render_comparison_frame(slide: Dict[str, Any]) -> str:
    body = slide["body_latex"]
    if "\\begin{columns}" not in body:
        body = (
            "\\begin{columns}[T]\n"
            "\\begin{column}{0.62\\textwidth}\n"
            f"{body}\n"
            "\\end{column}\n"
            "\\begin{column}{0.34\\textwidth}\n"
            "\\begin{block}{Contrast}\\small Compare the key cases or perspectives.\\end{block}\n"
            "\\end{column}\n"
            "\\end{columns}"
        )
    rendered = dict(slide)
    rendered["body_latex"] = body
    return render_basic_frame(rendered)


def render_concept_frame(slide: Dict[str, Any]) -> str:
    body = slide["body_latex"]
    if len(slide["body_latex_lines"]) <= 2 and "\\begin{block}" not in body:
        body = "\\small " + body
    rendered = dict(slide)
    rendered["body_latex"] = body
    return render_basic_frame(rendered)


def render_conclusion_frame(slide: Dict[str, Any]) -> str:
    body = slide["body_latex"]
    lowered = body.lower()
    if "key takeaway" not in lowered:
        body = "\\begin{center}\\textbf{Key Takeaway}\\end{center}\n\n" + body
    rendered = dict(slide)
    rendered["body_latex"] = body
    return render_basic_frame(rendered)


def render_code_frame(slide: Dict[str, Any]) -> str:
    frame_options = "[fragile]" if "\\begin{verbatim}" in slide["body_latex"] or "\\end{verbatim}" in slide["body_latex"] else ""
    return render_basic_frame(slide, frame_options=frame_options)


FRAME_RENDERERS = {
    "story": render_story_frame,
    "interaction": render_interaction_frame,
    "comparison": render_comparison_frame,
    "concept": render_concept_frame,
    "conclusion": render_conclusion_frame,
    "code": render_code_frame,
}


def render_beamer_from_template(slide_json: Dict[str, Any], template_path: str, output_tex_path: str) -> str:
    template_text = Path(template_path).read_text(encoding="utf-8")
    rendered_frames = "\n\n".join(FRAME_RENDERERS[slide["layout_type"]](slide) for slide in slide_json["slides"])
    rendered_document = (
        template_text.replace("{{TITLE}}", latex_escape_text(slide_json["title"]))
        .replace("{{SUBTITLE}}", latex_escape_text(slide_json["subtitle"]))
        .replace("{{AUTHOR}}", latex_escape_text(slide_json["author"]))
        .replace("{{GENERATED_FRAMES}}", rendered_frames)
    )
    save_text_file(rendered_document, output_tex_path)
    return rendered_document


def find_latex_compiler() -> Optional[str]:
    for compiler in ("pdflatex", "xelatex", "lualatex", "tectonic"):
        try:
            result = subprocess.run(
                [compiler, "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except FileNotFoundError:
            continue
        if result.returncode == 0:
            return compiler
    return None


def compile_latex_to_pdf(tex_path: str, output_dir: str) -> Tuple[bool, str, Optional[str]]:
    tex_file = Path(tex_path)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    log_path = output_path / "compile.log"
    pdf_path = output_path / f"{tex_file.stem}.pdf"
    compiler = find_latex_compiler()

    if not compiler:
        save_text_file("No LaTeX compiler found on PATH. Install MiKTeX, TeX Live, or Tectonic.\n", str(log_path))
        return False, str(log_path), None

    command = [
        compiler,
        "-interaction=nonstopmode",
        "-halt-on-error",
        f"-output-directory={output_path}",
        tex_file.name,
    ]

    log_chunks: List[str] = []
    try:
        for run_index in range(2):
            result = subprocess.run(
                command,
                cwd=tex_file.parent,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            log_chunks.append(f"===== compile run {run_index + 1} =====\n")
            log_chunks.append(result.stdout)
            log_chunks.append("\n")
            log_chunks.append(result.stderr)
            log_chunks.append("\n")
            if result.returncode != 0:
                save_text_file("".join(log_chunks), str(log_path))
                return False, str(log_path), None
    except FileNotFoundError:
        save_text_file("pdflatex executable was not found on PATH.\n", str(log_path))
        return False, str(log_path), None
    except Exception as exc:
        save_text_file(f"Unexpected compile error:\n{exc}\n", str(log_path))
        return False, str(log_path), None

    save_text_file("".join(log_chunks), str(log_path))
    return pdf_path.exists(), str(log_path), str(pdf_path) if pdf_path.exists() else None


def validate_and_repair_slide_json(
    slide_json: Dict[str, Any],
    prompt: str,
    topic: str,
    selected_style: str,
    package_dir: Path,
) -> Tuple[Dict[str, Any], bool, bool, bool, List[str], List[str]]:
    repair_paths = {
        "topic": package_dir / "topic_repair_raw_response.txt",
        "layout": package_dir / "layout_repair_raw_response.txt",
        "density": package_dir / "density_repair_raw_response.txt",
        "structure": package_dir / "structure_repair_raw_response.txt",
    }
    saved_json_paths = {
        "topic": package_dir / "slides_topic_repaired.json",
        "layout": package_dir / "slides_layout_repaired.json",
        "density": package_dir / "slides_density_repaired.json",
        "structure": package_dir / "slides_structure_repaired.json",
    }

    topic_passed = False
    layout_passed = False
    structure_passed = False
    density_warnings: List[str] = []
    repair_files: List[str] = []

    try:
        validate_topic_relevance(slide_json, topic)
        topic_passed = True
    except ValueError as exc:
        slide_json = repair_topic_alignment_with_gemini(
            prompt,
            slide_json,
            topic,
            str(exc),
            repair_paths["topic"],
            selected_style=selected_style,
        )
        save_json_file(slide_json, saved_json_paths["topic"])
        repair_files.extend([str(repair_paths["topic"]), str(saved_json_paths["topic"])])
        validate_topic_relevance(slide_json, topic)
        topic_passed = True

    try:
        validate_layout_distribution(slide_json, selected_style)
        layout_passed = True
    except ValueError as exc:
        slide_json = repair_layout_distribution_with_gemini(
            prompt, slide_json, selected_style, str(exc), repair_paths["layout"]
        )
        save_json_file(slide_json, saved_json_paths["layout"])
        repair_files.extend([str(repair_paths["layout"]), str(saved_json_paths["layout"])])
        validate_layout_distribution(slide_json, selected_style)
        layout_passed = True

    density_warnings = validate_slide_density(slide_json, selected_style)
    if density_warnings:
        slide_json = repair_density_with_gemini(prompt, slide_json, selected_style, density_warnings, repair_paths["density"])
        save_json_file(slide_json, saved_json_paths["density"])
        repair_files.extend([str(repair_paths["density"]), str(saved_json_paths["density"])])
        density_warnings = validate_slide_density(slide_json, selected_style)

    try:
        validate_latex_structure(slide_json)
        structure_passed = True
    except ValueError as exc:
        slide_json = repair_latex_structure_with_gemini(
            prompt,
            slide_json,
            str(exc),
            repair_paths["structure"],
            selected_style=selected_style,
        )
        save_json_file(slide_json, saved_json_paths["structure"])
        repair_files.extend([str(repair_paths["structure"]), str(saved_json_paths["structure"])])
        validate_latex_structure(slide_json)
        structure_passed = True

    return slide_json, topic_passed, layout_passed, structure_passed, density_warnings, repair_files


def write_quality_report(
    path: Path,
    topic: str,
    selected_style: str,
    chosen_courses: List[str],
    retrieved_chunk_count: int,
    slide_json: Optional[Dict[str, Any]],
    density_warnings: List[str],
    topic_validation_passed: bool,
    layout_validation_passed: bool,
    structure_validation_passed: bool,
    compile_success: bool,
    pdf_path: Optional[str],
    error_message: Optional[str],
) -> None:
    layout_counts: Dict[str, int] = defaultdict(int)
    slide_count = 0
    if slide_json:
        slide_count = len(slide_json["slides"])
        for slide in slide_json["slides"]:
            layout_counts[slide["layout_type"]] += 1

    report = {
        "topic": topic,
        "selected_style": selected_style,
        "chosen_courses": chosen_courses,
        "retrieved_chunk_count": retrieved_chunk_count,
        "slide_count": slide_count,
        "layout_counts": dict(layout_counts),
        "density_warnings": density_warnings,
        "topic_validation_passed": topic_validation_passed,
        "layout_validation_passed": layout_validation_passed,
        "structure_validation_passed": structure_validation_passed,
        "compile_success": compile_success,
        "pdf_path": pdf_path,
        "error_message": error_message,
    }
    save_json_file(report, path)


def generate_presentation_package(
    topic: str,
    student_profile_text: Optional[str] = None,
    classroom_profile_text: Optional[str] = None,
    preferred_style: Optional[str] = None,
    slide_count: int = 7,
    output_dir: Optional[str] = None,
    report_data: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    profile_text = (student_profile_text or classroom_profile_text or "").strip()
    if not profile_text:
        profile_text = "No detailed profile was provided. Use a balanced, accessible teaching approach."

    style_inference_payload = explain_style_inference(profile_text, report_data if not preferred_style else None)
    selected_style = infer_presentation_style(profile_text, preferred_style, report_data)
    safe_topic = sanitize_filename(topic, fallback="topic")
    base_output_dir = Path(output_dir) if output_dir else Path("generated_presentations")
    package_dir = base_output_dir / f"{safe_topic}_{selected_style}"
    package_dir.mkdir(parents=True, exist_ok=True)
    clamped_slide_count = min(max(slide_count, 6), 8)
    template_path = resolve_template_path()

    prompt_path = package_dir / "prompt.txt"
    style_inference_path = package_dir / "style_inference.json"
    json_path = package_dir / "slides.json"
    raw_response_path = package_dir / "raw_response.txt"
    cleaned_response_path = package_dir / "cleaned_response.txt"
    repaired_raw_response_path = package_dir / "repaired_raw_response.txt"
    repaired_cleaned_response_path = package_dir / "repaired_cleaned_response.txt"
    retrieved_context_path = package_dir / "retrieved_context.txt"
    tex_path = package_dir / "slides.tex"
    quality_report_path = package_dir / "quality_report.json"
    generation_error_log_path = package_dir / "generation_error.log"
    compile_log_path: Optional[str] = None
    pdf_path: Optional[str] = None
    error_message: Optional[str] = None
    prompt = ""
    slide_json: Optional[Dict[str, Any]] = None
    chosen_courses: List[str] = []
    retrieved_chunks: List[Dict[str, Any]] = []
    repair_files: List[str] = []
    density_warnings: List[str] = []
    topic_validation_passed = False
    layout_validation_passed = False
    structure_validation_passed = False
    compile_success = False

    repaired_parse_error_log_path = package_dir / "repaired_parse_error.log"

    if preferred_style:
        explicit_blend = {style_name: 0.0 for style_name in ("example", "process", "technical", "code")}
        explicit_blend[selected_style] = 100.0
        style_inference_payload: Dict[str, Any] = {
            "scores": explicit_blend,
            "normalized_percentages": explicit_blend,
            "selected_style": selected_style,
            "secondary_style": None,
            "confidence": "explicit",
            "teaching_blend": explicit_blend,
            "top_reasons": ["User selected the presentation style explicitly."],
            "profile_summary": "explicit user override",
            "cluster_summaries": [],
        }
    save_json_file(style_inference_payload, style_inference_path)

    try:
        try:
            rag_context, chosen_courses, retrieved_chunks = retrieve_context_for_presentation(topic)
        except Exception as retrieval_exc:
            rag_context = ""
            chosen_courses = []
            retrieved_chunks = []
            save_text_file(
                f"RAG retrieval failed. Falling back to general knowledge.\n{type(retrieval_exc).__name__}: {retrieval_exc}\n",
                str(retrieved_context_path),
            )
        else:
            if rag_context:
                retrieved_context_text = (
                    f"Chosen courses: {', '.join(chosen_courses) if chosen_courses else '(none)'}\n"
                    f"Retrieved chunk count: {len(retrieved_chunks)}\n\n"
                    f"{rag_context}"
                )
                save_text_file(retrieved_context_text, str(retrieved_context_path))
            else:
                save_text_file("No RAG context was found. Use general knowledge only.\n", str(retrieved_context_path))

        prompt, raw_response_text = generate_slide_json(
            topic=topic,
            style=selected_style,
            slide_count=clamped_slide_count,
            profile_text=profile_text,
            rag_context=rag_context,
            chosen_courses=chosen_courses,
            style_explanation=style_inference_payload,
        )
        save_text_file(prompt, str(prompt_path))
        save_text_file(raw_response_text, str(raw_response_path))

        slide_json = parse_json_with_repair(
            raw_response_text,
            prompt,
            clamped_slide_count,
            {
                "cleaned_response": cleaned_response_path,
                "repaired_raw_response": repaired_raw_response_path,
                "repaired_cleaned_response": repaired_cleaned_response_path,
                "repaired_parse_error": repaired_parse_error_log_path,
            },
            selected_style=selected_style,
        )

        slide_json, topic_validation_passed, layout_validation_passed, structure_validation_passed, density_warnings, validation_repairs = validate_and_repair_slide_json(
            slide_json,
            prompt,
            topic,
            selected_style,
            package_dir,
        )
        repair_files.extend(validation_repairs)
        save_json_file(slide_json, json_path)

        render_beamer_from_template(slide_json, str(template_path), str(tex_path))
        latest_slide_json = slide_json

        for attempt in range(MAX_COMPILE_REPAIR_ATTEMPTS + 1):
            compile_success, compile_log_path, pdf_path = compile_latex_to_pdf(str(tex_path), str(package_dir))
            if compile_success:
                break

            if attempt >= MAX_COMPILE_REPAIR_ATTEMPTS:
                error_message = f"LaTeX compile failed after {MAX_COMPILE_REPAIR_ATTEMPTS} repair attempts."
                break

            compile_log_text = Path(compile_log_path).read_text(encoding="utf-8", errors="replace") if compile_log_path else ""
            compile_repair_raw_path = package_dir / f"compile_repair_attempt_{attempt + 1}_raw_response.txt"
            compile_repair_json_path = package_dir / f"slides_compile_repair_attempt_{attempt + 1}.json"
            latest_slide_json = repair_latex_with_gemini(
                prompt,
                latest_slide_json,
                compile_log_text,
                compile_repair_raw_path,
                selected_style=selected_style,
            )
            validate_latex_structure(latest_slide_json)
            save_json_file(latest_slide_json, compile_repair_json_path)
            repair_files.extend([str(compile_repair_raw_path), str(compile_repair_json_path)])
            render_beamer_from_template(latest_slide_json, str(template_path), str(tex_path))

        slide_json = latest_slide_json

    except Exception as exc:
        error_message = str(exc)
        save_text_file(f"{type(exc).__name__}: {exc}\n", str(generation_error_log_path))

    write_quality_report(
        quality_report_path,
        topic,
        selected_style,
        chosen_courses,
        len(retrieved_chunks),
        slide_json,
        density_warnings,
        topic_validation_passed,
        layout_validation_passed,
        structure_validation_passed,
        compile_success,
        pdf_path,
        error_message,
    )

    return {
        "topic": topic,
        "selected_style": selected_style,
        "generated_prompt": prompt,
        "style_inference_path": str(style_inference_path),
        "prompt_path": str(prompt_path),
        "template_path": str(template_path),
        "raw_response_path": str(raw_response_path),
        "cleaned_response_path": str(cleaned_response_path),
        "json_path": str(json_path),
        "retrieved_context_path": str(retrieved_context_path),
        "tex_path": str(tex_path),
        "pdf_path": pdf_path,
        "compile_success": compile_success,
        "compile_log_path": compile_log_path,
        "quality_report_path": str(quality_report_path),
        "generation_error_log_path": str(generation_error_log_path) if generation_error_log_path.exists() else None,
        "chosen_courses": chosen_courses,
        "retrieved_chunk_count": len(retrieved_chunks),
        "repaired_raw_response_path": str(repaired_raw_response_path) if repaired_raw_response_path.exists() else None,
        "repaired_cleaned_response_path": (
            str(repaired_cleaned_response_path) if repaired_cleaned_response_path.exists() else None
        ),
        "repaired_parse_error_log_path": (
            str(repaired_parse_error_log_path) if repaired_parse_error_log_path.exists() else None
        ),
        "repair_files": repair_files,
        "error_message": error_message,
    }


# -------------------------
# INTERACTIVE FLOWS
# -------------------------
def run_qa_mode(classroom_profile_text: str) -> None:
    while True:
        question = input("\nSoru yaz (geri donmek icin bos birak): ").strip()
        if not question:
            break

        tokens = apply_aliases(question, normalize_course_tokens(question))
        week_no = parse_week(question)
        filter_token = pick_best_filter_token(tokens)

        enriched_question = question
        if tokens:
            enriched_question += "\nCourse tokens: " + ", ".join(tokens)
        if week_no is not None:
            enriched_question += f"\nWEEKLY_COURSE_PLAN week: {week_no}\nweek: {week_no}\nHafta {week_no}"

        question_embedding = embed_query(enriched_question)
        chosen_courses: List[str] = []

        if filter_token:
            chunks = rpc_match(question_embedding, k=18, course_code_filter=filter_token)
            if not chunks and len(tokens) >= 2:
                chunks = rpc_match(question_embedding, k=18, course_code_filter=tokens[1])
            chosen_courses = rank_courses(chunks, top_n=1) if chunks else []
        else:
            broad_chunks = rpc_match(question_embedding, k=16, course_code_filter=None)
            top_courses = rank_courses(broad_chunks, top_n=3)

            refined_chunks: List[Dict[str, Any]] = []
            for course_code in top_courses:
                refined_chunks.extend(rpc_match(question_embedding, k=14, course_code_filter=course_code))

            chunks = keep_only_courses(refined_chunks, top_courses, per_course=6)
            chosen_courses = top_courses

        chunks.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
        context = build_context(chunks)

        print_retrieved(chunks)
        if chosen_courses:
            print(f"\n[INFO] Chosen courses: {', '.join(chosen_courses)}")

        print("\n--- ANSWER ---")
        print(ask_gemini(question, context, chosen_courses, classroom_profile_text))


def run_presentation_mode(classroom_profile_text: str, report_data: Optional[List[Dict[str, Any]]] = None) -> None:
    while True:
        topic = input("\nPresentation topic (blank to go back): ").strip()
        if not topic:
            break

        preferred_style = input("Preferred style [example/process/technical/code] (optional): ").strip().lower()
        preferred_style = preferred_style or None

        use_classroom_profile = input("Use classroom profile? [Y/n]: ").strip().lower()
        if use_classroom_profile in {"", "y", "yes"}:
            profile_text = classroom_profile_text
        else:
            profile_text = input("Paste student/profile summary text (optional): ").strip()

        if preferred_style is None:
            style_info = explain_style_inference(profile_text, report_data)
            print("\n--- STYLE INFERENCE ---")
            print(f"Selected style: {style_info['selected_style']}")
            print(f"Secondary style: {style_info.get('secondary_style') or '(none)'}")
            print(f"Confidence: {style_info.get('confidence', 'medium')}")
            print("\nScores:")
            print(f"example: {style_info['scores'].get('example', 0)}")
            print(f"process: {style_info['scores'].get('process', 0)}")
            print(f"technical: {style_info['scores'].get('technical', 0)}")
            print(f"code: {style_info['scores'].get('code', 0)}")
            print("\nTeaching blend:")
            print(f"example: {style_info['teaching_blend'].get('example', 0)}%")
            print(f"process: {style_info['teaching_blend'].get('process', 0)}%")
            print(f"technical: {style_info['teaching_blend'].get('technical', 0)}%")
            print(f"code: {style_info['teaching_blend'].get('code', 0)}%")
            print("\nWhy:")
            for reason in style_info["top_reasons"]:
                print(f"- {reason}")
        else:
            print("\n--- STYLE SELECTION ---")
            print(f"User selected style: {preferred_style}")
            print("Class-based inference skipped.")

        slide_count_raw = input("Slide count (default 7): ").strip()
        try:
            slide_count = int(slide_count_raw) if slide_count_raw else 7
        except ValueError:
            print("[WARN] Invalid slide count. Falling back to 7.")
            slide_count = 7

        output_dir_raw = input("Output directory (default generated_presentations): ").strip()
        output_dir = output_dir_raw or None

        print("\n[INFO] Generating Beamer package with Gemini...")
        result = generate_presentation_package(
            topic=topic,
            classroom_profile_text=profile_text if use_classroom_profile in {"", "y", "yes"} else None,
            student_profile_text=None if use_classroom_profile in {"", "y", "yes"} else profile_text,
            preferred_style=preferred_style,
            slide_count=slide_count,
            output_dir=output_dir,
            report_data=report_data,
        )

        print("\n--- PRESENTATION RESULT ---")
        print(f"Topic: {result['topic']}")
        print(f"Selected style: {result['selected_style']}")
        print(f"Compile success: {result['compile_success']}")
        print(f"Style inference path: {result['style_inference_path']}")
        print(f"Prompt path: {result['prompt_path']}")
        print(f"Template path: {result['template_path']}")
        print(f"Raw response path: {result['raw_response_path']}")
        print(f"Cleaned response path: {result['cleaned_response_path']}")
        print(f"JSON path: {result['json_path']}")
        print(f"Retrieved context path: {result['retrieved_context_path']}")
        print(f"TEX path: {result['tex_path']}")
        print(f"PDF path: {result['pdf_path']}")
        print(f"Compile log: {result['compile_log_path']}")
        print(f"Quality report path: {result['quality_report_path']}")
        print(f"Chosen courses: {', '.join(result['chosen_courses']) if result['chosen_courses'] else '(none)'}")
        print(f"Retrieved chunk count: {result['retrieved_chunk_count']}")
        if result["generation_error_log_path"]:
            print(f"Generation error log: {result['generation_error_log_path']}")
        if result["repaired_raw_response_path"]:
            print(f"Repaired raw response path: {result['repaired_raw_response_path']}")
        if result["repaired_cleaned_response_path"]:
            print(f"Repaired cleaned response path: {result['repaired_cleaned_response_path']}")
        if result["repaired_parse_error_log_path"]:
            print(f"Repaired parse error log: {result['repaired_parse_error_log_path']}")
        for repair_file in result["repair_files"]:
            print(f"Repair file: {repair_file}")
        if result["error_message"]:
            print(f"Error: {result['error_message']}")

        print("\n--- GENERATED PROMPT ---")
        print(result["generated_prompt"])


def main() -> None:
    report_data = load_academic_report()
    classroom_profile_text = build_classroom_profile()
    print("\n[INFO] Classroom cluster profiles loaded.")

    while True:
        print("\nSelect mode:")
        print("1. Normal QA mode")
        print("2. Presentation generation mode")
        print("Press Enter to exit")
        mode = input("> ").strip()

        if not mode:
            break
        if mode == "1":
            run_qa_mode(classroom_profile_text)
        elif mode == "2":
            run_presentation_mode(classroom_profile_text, report_data)
        else:
            print("[WARN] Please choose 1, 2, or press Enter to exit.")


if __name__ == "__main__":
    main()
