# 🗺️ Core_Map

### *Google Maps for Software Architecture & Debugging Intelligence.*

🚀 **[Live API Endpoint](https://core-map.onrender.com/)** | 📑 **[Interactive Swagger Docs](https://core-map.onrender.com/docs)**

**The core problem:** Humans cannot mentally model large, legacy software systems efficiently. While modern AI assistants excel at writing isolated code snippets, they lack the macroscopic context needed to help developers navigate, trace, and debug complex, highly-coupled architectures.

**Core_Map** bridges this gap. It is an AI-assisted codebase understanding platform designed to help engineers build accurate mental models of massive codebases in minutes, not weeks.

---

## 🚀 Key Capabilities

Instead of acting as a code-generation wrapper, Core_Map focuses entirely on **system comprehension**:

* **Static Architecture Visualization:** Automatically parses your repository structure to generate interactive dependency graphs.
* **Feature Flow Tracing:** Maps sequential execution paths across files and services.
* **Systemic Risk & Hotspot Detection:** Highlights over-coupled, highly complex modules that act as blast-radius risks.
* **Contextual Debugging Intelligence:** Processes codebase relationships to isolate exactly *where* to look when things break, providing high-probability starting points.

---

## 🛠️ Tech Stack & Architecture

Core_Map leverages deterministic static analysis combined with LLM semantic reasoning to map codebases reliably.

* **Backend Analysis Layer:** FastAPI (Python)
* **AI Intelligence Layer:** Google Gemini LLM (Semantic analysis & architecture summaries)
* **Frontend Visualization:** Planned interactive graph UI (Cytoscape.js / D3.js)

---

## 🗺️ Roadmap & Development Plan

### Phase 1: Core Foundation (Current)
* [ ] Repository ingestion & directory structure parsing (`engine.py`).
* [ ] Base dependency graph generation logic.
* [ ] Simple text/graph visualizer framework.

### Phase 2: Contextual Intelligence (Gemini Integration)
* [ ] Hotspot and complexity scoring mapped directly onto the architecture.
* [ ] Semantic search across code semantics using Gemini embeddings.
* [ ] End-to-end feature flow mapping.

### Phase 3: Debugging & Ingestion
* [ ] Stack trace parsing and root-cause mapping.
* [ ] Automated "Onboarding Summary" generation for new contributors.

---

## 💻 Quick Start (Local Development)

*(Note: This is an active project in early development.)*

### Prerequisites
* Python 3.10+
* A Gemini API Key

### Setup
1. Clone the repository and navigate into it:
   ```bash
   git clone [https://github.com/prachi46a2-tech/Core_Map.git](https://github.com/prachi46a2-tech/Core_Map.git)
   cd Core_Map
