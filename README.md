# Aura AI — Advanced Modular AI RPG Engine

Aura AI is a high-end, immersive narrative engine for Telegram, designed to create a lifelike AI companion. This project demonstrates a professional approach to building complex asynchronous systems integrated with Generative AI (LLMs and Image Generation).

## 🚀 Key Features

*   **Modular Architecture:** Structured with a clear separation of concerns (Handlers, Services, Database Layer, and Middlewares) for maximum scalability.
*   **Dynamic Roleplay System:** Supports multiple interactive scenarios (Survival, Sci-Fi, Noir, Fantasy) with unique "mid-story twists" triggered by dialogue progress.
*   **AI-Driven Contextual Memory:** Features a "Mind" system that automatically extracts and retains key user facts to maintain long-term immersion.
*   **Automated Media Pipeline:** Integrated with **RunPod Serverless API** for real-time, context-aware image generation (SDXL/Pony V6) with consistent character DNA.
*   **Advanced Localization:** Full i18n support (RU, UK, EN) covering UI buttons, system alerts, and AI-generated responses.
*   **SaaS & Monetization:** Ready-to-use economic model with tiered subscriptions and payment gateway integration (Telegram Stars & CryptoBot).

## 🛠 Tech Stack

*   **Language:** Python 3.11+ (Asynchronous)
*   **Framework:** [aiogram 3.x](https://github.com/aiogram/aiogram)
*   **Database:** PostgreSQL + SQLAlchemy 2.0 (Async engine)
*   **AI Brain:** OpenRouter API (Mistral Large 2407 / Claude 3.5 Sonnet)
*   **Visuals:** RunPod Serverless API (Stable Diffusion)
*   **Environment:** Virtualenv, Dotenv for secure configuration.

## 📁 Project Structure

```text
├── bot/
│   ├── data/          # Localization strings and scenario data
│   ├── db/            # SQLAlchemy models and async queries
│   ├── handlers/      # Modular command and message logic
│   ├── keyboards/     # Dynamic inline and reply layouts
│   ├── middlewares/   # Database session and anti-flood management
│   └── services/      # AI text and image generation logic
├── assets/            # UI images and previews
├── downloads/         # Cinematic intro videos
├── main.py            # Application entry point
└── config.py          # Configuration and ENV loading
```
## ⚙️ Setup & Installation
```text
Clone the repository:
git clone https://github.com/omelchenkodima2802-cyber/aura-ai-engine.git
Configure Environment:
Create a .env file based on .env.example and fill in your API keys.
Install Dependencies:
pip install -r requirements.txt
Run the Bot:
python main.py
