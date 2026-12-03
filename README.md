# Course Teaching Assistant

Supabase'teki ders verilerini EVREN ile sorgulayan FastAPI + React tabanlı RAG arayüzü. Mevcut RAG vektörleriyle uyumluluk için sorgu embedding'leri Gemini ile üretilmeye devam eder.

## Gereksinimler

- Python 3.10+
- Node.js 18+
- EVREN ve Gemini API anahtarları
- `course_chunks` verileri ve `match_course_chunks_smart` RPC'si hazır bir Supabase projesi

## Kurulum ve çalıştırma

```powershell
git clone <REPO_URL>
cd <REPO_KLASORU>

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Copy-Item .env.example .env
```

`.env` dosyasına `SUPABASE_URL`, `SUPABASE_KEY`, `GEMINI_API_KEY` ve `EVREN_API_KEY` değerlerini girin. `EVREN_MODEL` varsayılan olarak `auto` değerini kullanır. Ardından iki ayrı terminal açın.

EVREN ilk istekte `terms_not_accepted` hatası verirse hesabınızdan güncel kullanım şartlarını onaylayın. Anahtarınıza açık modelleri `python list_models.py` ile görebilirsiniz.

**Terminal 1 - backend:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --port 8000
```

**Terminal 2 - arayuz:**

```powershell
npm.cmd ci
npm.cmd run dev
```

Tarayıcıda <http://localhost:5173> adresini açın. Backend kontrolü: <http://localhost:8000/api/health>.

> macOS/Linux'ta sanal ortamı `source .venv/bin/activate`, `.env` dosyasını `cp .env.example .env` ile oluşturun; `npm.cmd` yerine `npm` kullanın.
