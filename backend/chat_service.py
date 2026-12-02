from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.schemas import ChatMessage, ChatResponse, ChunkSource
from rag_test_gemini import (
    CHAT_MODEL,
    apply_aliases,
    build_classroom_profile,
    client,
    embed_query,
    keep_only_courses,
    normalize_course_tokens,
    parse_week,
    pick_best_filter_token,
    rank_courses,
    rpc_match,
)


def _format_history(history: Optional[List[ChatMessage]]) -> str:
    if not history:
        return "(yok)"

    lines: List[str] = []
    for item in history:
        role = "Kullanici" if item.role == "user" else "Asistan"
        lines.append(f"{role}: {item.content}")
    return "\n".join(lines)


def _enrich_question(message: str, tokens: List[str], week_no: Optional[int]) -> str:
    enriched_question = message
    if tokens:
        enriched_question += "\nCourse tokens: " + ", ".join(tokens)
    if week_no is not None:
        enriched_question += f"\nWEEKLY_COURSE_PLAN week: {week_no}\nweek: {week_no}\nHafta {week_no}"
    return enriched_question


def _assign_citations(chunks: List[Dict[str, Any]]) -> List[ChunkSource]:
    cited_chunks: List[ChunkSource] = []
    for index, chunk in enumerate(chunks, start=1):
        course_id = chunk.get("course_id")
        chunk_id = chunk.get("chunk_id")
        cited_chunks.append(
            ChunkSource(
                citation_id=f"C{index}",
                course_code=chunk.get("course_code"),
                course_id=str(course_id) if course_id is not None else None,
                chunk_id=str(chunk_id) if chunk_id is not None else None,
                chunk_index=chunk.get("chunk_index"),
                score=float(chunk.get("score", 0.0)),
                text=chunk.get("chunk_text") or chunk.get("text") or "",
            )
        )
    return cited_chunks


def _build_context(chunks: List[ChunkSource]) -> str:
    if not chunks:
        return "Bu konuda yeterli chunk bulunamadi."

    parts: List[str] = []
    for chunk in chunks:
        parts.append(
            "\n".join(
                [
                    f"[{chunk.citation_id}]",
                    f"course={chunk.course_code or ''}",
                    f"course_id={chunk.course_id or ''}",
                    f"chunk_id={chunk.chunk_id or ''}",
                    f"chunk_index={chunk.chunk_index if chunk.chunk_index is not None else ''}",
                    f"score={chunk.score:.3f}",
                    "text:",
                    chunk.text,
                ]
            )
        )
    return "\n\n".join(parts)


def _generate_answer(
    message: str,
    history: Optional[List[ChatMessage]],
    chosen_courses: List[str],
    chunks: List[ChunkSource],
) -> str:
    courses_line = ", ".join(chosen_courses) if chosen_courses else "(belirlenemedi)"
    classroom_profile = build_classroom_profile()
    context = _build_context(chunks)
    history_text = _format_history(history)

    prompt = f"""
Sen bir universite ders anlatim ve ogretim tasarimi asistanisin.

Gorevin:
- Kullanici sorusuna Turkce ve Markdown formatinda cevap ver.
- Yalnizca saglanan context ve konusma gecmisiyle tutarli bilgi ver.
- Context'te olmayan resmi ders kurali, hafta icerigi veya katalog bilgisini uydurma.
- Eger context yetersizse bunu acikca belirt: "Bu konuda yeterli chunk bulunamadi."
- Pedagojik ve pratik ogretim onerileri ver.

Format kurallari:
- Cevap mutlaka temiz Markdown formatinda olsun.
- Ana baslik icin `#`, ana bolumler icin `##`, alt bolumler icin `###` kullan.
- Her basliktan sonra bos satir birak.
- Her paragraf arasinda bos satir birak.
- Cok uzun paragraf yazma; paragraflar en fazla 3-4 satir olsun.
- Cevap tek blok duvar metin gibi gorunmesin.
- Gereksiz uzun giris yapma.
- Kume analizlerini uzun duz paragraf olarak yazma; gerekiyorsa bullet list halinde ver.
- Pedagojik onerileri ayri bir `## Pedagojik Oneriler` bolumunde yaz.
- Onerileri bullet list halinde ve somut bicimde ver.
- Onemli kavramlari `**bold**` ile vurgula.
- Cevap sade, akademik ve okunabilir Turkce olsun.
- Context yetersizse bunu ayri ve kisa bir bolumde belirt.

Tercih edilen yapi:
- `# Ders Adi: Kisa Degerlendirme`
- Kisa bir giris paragrafi
- `## 1. Ana Zorlanma Alani`
- Kisa aciklama paragrafi
- `### Ilgili Ogrenci Gruplari`
- Bullet list
- `## 2. Ana Zorlanma Alani` gibi devam eden bolumler
- `## Pedagojik Oneriler`
- `## Kisa Sonuc`

Atif kurallari:
- Context'ten yararlandigin bilgi icin uygun yerlerde [C1], [C2] gibi citation kullan.
- Gereksiz yere her cumleye citation koyma.
- Kullanmadigin chunk'a atif yapma.
- Citationlari basliklarin icine koyma.

Secilen ders(ler):
{courses_line}

Sinif Profili:
{classroom_profile}

Konusma Gecmisi:
{history_text}

Kullanici Sorusu:
{message}

Context:
{context}
"""
    response = client.models.generate_content(model=CHAT_MODEL, contents=prompt)
    return (response.text or "").strip()


def answer_chat(message: str, history: Optional[List[ChatMessage]] = None) -> ChatResponse:
    try:
        tokens = apply_aliases(message, normalize_course_tokens(message))
        week_no = parse_week(message)
        filter_token = pick_best_filter_token(tokens)
        enriched_query = _enrich_question(message, tokens, week_no)
        query_embedding = embed_query(enriched_query)

        chosen_courses: List[str] = []
        chunks: List[Dict[str, Any]]

        if filter_token:
            chunks = rpc_match(query_embedding, k=18, course_code_filter=filter_token)
            if not chunks and len(tokens) >= 2:
                chunks = rpc_match(query_embedding, k=18, course_code_filter=tokens[1])
            chosen_courses = rank_courses(chunks, top_n=1) if chunks else []
        else:
            broad_chunks = rpc_match(query_embedding, k=16, course_code_filter=None)
            top_courses = rank_courses(broad_chunks, top_n=3)

            refined_chunks: List[Dict[str, Any]] = []
            for course_code in top_courses:
                refined_chunks.extend(rpc_match(query_embedding, k=14, course_code_filter=course_code))

            chunks = keep_only_courses(refined_chunks, top_courses, per_course=6)
            chosen_courses = top_courses

        chunks.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
        chunk_sources = _assign_citations(chunks)
        answer = _generate_answer(message, history, chosen_courses, chunk_sources)

        return ChatResponse(
            answer=answer,
            chosen_courses=chosen_courses,
            chunks=chunk_sources,
            error=None,
        )
    except Exception as exc:
        return ChatResponse(
            answer="",
            chosen_courses=[],
            chunks=[],
            error=str(exc),
        )
