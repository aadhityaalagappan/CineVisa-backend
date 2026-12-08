# 🎬 CineVisa – Agentic AI Backend

CineVisa is an AI-powered, cross-cultural movie and TV series discovery
platform designed to help users discover entertainment beyond language
and geographical barriers.

Unlike traditional recommendation systems that rely primarily on genres,
ratings, and popularity, CineVisa uses a multi-agent AI architecture to
understand individual tastes, interpret viewing intent, retrieve relevant
content, and deliver explainable, personalized recommendations.

## 🚀 Key Features

- **Taste DNA:** Builds a personalized entertainment profile based on
  storytelling preferences, emotional depth, pacing, character
  development, genres, and languages.
- **Editable Taste Profile:** Allows users to update their preferences
  as their interests evolve.
- **Conversational Discovery:** Supports natural language queries for
  movie and TV series recommendations.
- **Cross-Cultural Discovery:** Recommends entertainment across
  different languages, countries, and cultures.
- **Hybrid Retrieval:** Combines external entertainment metadata,
  catalog-based retrieval, and LLM-based reasoning.
- **Explainable Recommendations:** Provides personalized explanations
  for why each movie or series was recommended.
- **Intelligent Feedback:** Refines future recommendations using
  contextual user feedback.
- **Persistent Memory:** Maintains user preferences and conversational
  context across interactions.
- **Context-Aware Recommendations:** Separates long-term preferences
  from immediate viewing intent.

## 🧠 Multi-Agent Architecture

CineVisa uses specialized AI agents, each responsible for a specific
stage of the recommendation process.

| Agent | Responsibility |
|---|---|
| Taste Agent | Builds and maintains the user's Taste DNA |
| Intent Agent | Interprets natural language queries and viewing intent |
| Discovery Agent | Retrieves relevant movies and TV series |
| Similarity Agent | Evaluates candidates against user preferences |
| Feedback Agent | Processes feedback and refines personalization |

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[React Frontend] --> B[Backend API]
    B --> C[Agent Orchestration]

    C --> D[Taste Agent]
    C --> E[Intent Agent]

    D --> F[Discovery Agent]
    E --> F

    F --> G[Hybrid Retriever]

    G --> H[TMDB API]
    G --> I[Wikidata]
    G --> J[Local Catalog]

    H --> K[Similarity Agent]
    I --> K
    J --> K

    K --> L[Explainable Recommendations]
    L --> M[User Feedback]
    M --> N[Feedback Agent]
    N --> O[SQLite Taste Store]
    O --> D
```

## ⚙️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend development |
| FastAPI | REST API development |
| OpenAI GPT-4o-mini | Agent reasoning and language understanding |
| Pydantic | Structured outputs and data validation |
| SQLite | Persistent user preferences |
| TMDB API | Movie and TV series metadata |
| Wikidata | Cross-cultural knowledge retrieval |
| Jinja2 | Prompt template management |
| AsyncIO | Asynchronous operations |
| Uvicorn | ASGI application server |

## 🧬 Taste DNA vs. Viewing Intent

One of CineVisa's core design principles is separating long-term
entertainment preferences from immediate viewing intent.

### Taste DNA

Represents the user's long-term entertainment preferences.

Examples:

- Complex characters
- Emotional storytelling
- Unexpected plot twists
- Natural acting
- Strong character development
- Preferred languages and genres

Users can explicitly edit their Taste DNA without having to rebuild
their entire profile.

### Viewing Intent

Represents what the user wants to watch at a particular moment.

Examples:

- A Korean romantic drama with a happy ending.
- A Spanish crime thriller with fast pacing.
- A Turkish series similar to Kara Para Aşk.
- A supernatural horror movie released after 2015.

This separation allows users to explore different types of entertainment
without permanently modifying their established preferences.

## 🔍 Hybrid Retrieval Strategy

CineVisa combines structured metadata retrieval with AI-powered
recommendation reasoning.

The recommendation pipeline consists of:

1. Understanding the user's natural language query.
2. Extracting viewing intent and explicit constraints.
3. Retrieving relevant candidates from entertainment data sources.
4. Evaluating candidates against Taste DNA and viewing intent.
5. Filtering irrelevant and duplicate recommendations.
6. Ranking candidates based on contextual relevance.
7. Generating personalized recommendation explanations.

This approach reduces reliance on purely LLM-generated recommendations
and improves the relevance and grounding of discovered content.

## 🔄 Intelligent Feedback Mechanism

CineVisa treats feedback as a contextual personalization signal rather
than a simple like or dislike.

The feedback mechanism is designed to:

- Understand what the user liked or disliked about a recommendation.
- Distinguish title-specific feedback from general preferences.
- Refine future recommendation ranking.
- Avoid overriding unrelated entertainment preferences.
- Support explicit updates to Taste DNA.
- Improve recommendation relevance over time.

For example, enjoying a particular slow-paced romantic drama does not
automatically mean the user prefers slow-paced movies across every genre.

## 📡 API Overview

| Endpoint | Description |
|---|---|
| `/taste` | Manage user entertainment preferences |
| `/intent` | Extract viewing intent |
| `/discover` | Retrieve relevant entertainment content |
| `/recommend` | Generate personalized recommendations |
| `/feedback` | Process recommendation feedback |
| `/session` | Manage conversational context |

## 🛠️ Getting Started

### Prerequisites

- Python 3.10 or higher
- pip
- OpenAI API key
- TMDB API key
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/aadhitya98/cinevisa-backend.git
cd cinevisa-backend
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate the virtual environment on macOS or Linux:

```bash
source venv/bin/activate
```

On Windows:

```bash
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root.

```env
OPENAI_API_KEY=your_openai_api_key
TMDB_API_KEY=your_tmdb_api_key
```

Ensure that `.env` is included in `.gitignore` to prevent sensitive
credentials from being committed to version control.

### 5. Start the Backend

```bash
uvicorn main:app --reload
```

The backend will be available at:

```text
http://localhost:8000
```

Interactive API documentation:

```text
http://localhost:8000/docs
```

## 💬 Example Discovery Queries

- Recommend Turkish series similar to Kara Para Aşk.
- Find Korean romantic dramas with a happy ending.
- Recommend Spanish thrillers with unpredictable plot twists.
- Suggest emotional movies across different languages.
- Find supernatural horror movies released after 2015.
- Recommend movies with strong character development.
- Find underrated international TV series based on my Taste DNA.

## 🛡️ Security and Responsible AI

CineVisa's security and responsible AI design considerations include:

- Prompt injection prevention through prompt hardening.
- Structured input and output validation.
- Scoped external data retrieval.
- Secure environment variable management.
- Grounded recommendations using external entertainment metadata.
- User control over personalization and feedback.
- Cross-cultural diversity in recommendations.
- Transparent and explainable recommendation reasoning.

## 🧪 Evaluation and Testing

The evaluation strategy covers:

- Individual agent functionality.
- End-to-end recommendation workflows.
- Intent extraction accuracy.
- Recommendation relevance.
- Taste DNA personalization.
- Feedback interpretation.
- Duplicate recommendation prevention.
- External API integration.
- Prompt injection and adversarial inputs.
- Cross-language discovery.

## 🌍 What Makes CineVisa Different?

| Capability | Traditional Recommendation Systems | CineVisa |
|---|---|---|
| Personalization | Ratings and viewing history | Multi-dimensional Taste DNA |
| Discovery | Genre and keyword filters | Conversational discovery |
| Language Coverage | Often region-focused | Cross-cultural discovery |
| Recommendations | Popularity and similarity | Taste and intent-based ranking |
| Explainability | Limited | Personalized explanations |
| Feedback | Likes and dislikes | Contextual preference refinement |
| User Preferences | Implicit profiles | Editable Taste DNA |
| Architecture | Conventional recommendation engine | Specialized AI agents |

CineVisa aims to make entertainment discovery more personal,
transparent, and culturally inclusive by combining agentic AI,
structured retrieval, persistent memory, and contextual personalization.

## 🔮 Future Enhancements

- Streaming platform availability integration.
- Vector database-based semantic retrieval.
- Advanced recommendation ranking algorithms.
- Personalized watchlists and collections.
- Multi-user authentication and profile management.
- Multilingual conversational support.
- Recommendation diversity optimization.
- Agent observability and performance monitoring.
- Automated recommendation quality evaluation.

## 🖥️ Frontend Repository

The frontend is maintained separately to support independent
development and deployment.

[CineVisa Frontend](https://github.com/aadhitya98/cinevisa-frontend)

## 👨‍💻 Author

**Aadhitya Alagappan**

- Master's in Software Engineering, Northeastern University
- [GitHub](https://github.com/aadhitya98)
- [LinkedIn](https://www.linkedin.com/in/aadhitya-alagappan-002535129/)
- [Medium](https://medium.com/@aadhitya98)

---

**CineVisa — Discover stories beyond borders.**