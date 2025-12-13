# Post Generator Agent

A configurable agent that automatically generates social-media/blog posts, captions, and content drafts from prompts, templates, or structured inputs. Built to help creators, marketers, and teams quickly produce consistent, on-brand content with optional scheduling and publishing integrations.

> NOTE: This README is a comprehensive, editable template. Replace placeholders (SURROUNDING_CAPS) with your repo-specific details (languages, commands, env vars, examples).

Badges
- Build / CI: ![CI](https://img.shields.io/badge/ci-pending-lightgrey)
- License: ![License](https://img.shields.io/badge/license-MIT-brightgreen)
- Language breakdown: ![Languages](https://img.shields.io/github/languages/top/sharadvyas123/post-generator-agent)

Table of Contents
- [About](#about)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Configuration](#configuration)
  - [Run locally](#run-locally)
- [Usage](#usage)
  - [CLI examples](#cli-examples)
  - [API examples](#api-examples)
- [How it works (architecture)](#how-it-works-architecture)
- [Customization](#customization)
- [Development](#development)
- [Testing](#testing)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)
- [Contact](#contact)
- [Acknowledgements](#acknowledgements)
- [FAQ](#faq)

About
- A lightweight agent to generate social posts or article drafts from templates and structured inputs. It supports multiple output styles, tone controls, and can be extended to post directly to platform (Twitter/X) when configured with publishing adapters.

Features
- Generate posts from a single prompt.
- Multiple styles/tone options (formal, casual,meme).
- Template system with variable interpolation.
- Rate-limited batching and scheduling (optional).
- Config-driven: environment variables and config files.
- Extensible prompt and post-processing pipeline.

Tech Stack
- Language: Python 
- Runtime:  Python >=3.9
- Docker for containerized runs
- Google api keys 

Getting Started

Prerequisites
- Git
- Python
- An LLM API key of Google ai studio
- Optional: Docker

Installation
Clone the repo:
```bash
git clone https://github.com/sharadvyas123/post-generator-agent.git
cd post-generator-agent
```

Install dependencies 
```bash
python -m venv venv
# for linux
source venv/bin/activate
# for windows 
venv/Scripts/activate

pip install -r requirements.txt
```


Configuration
Create a .env file in the project root (or configure using the preferred config system). Example variables:
```env
GOOGLE_API_KEY = "YOUR_API_KEY"
```

Run locally
Start the agent:
```python
streamlit run app.py
# in another terminal run this 
python shceduler.py
```

How it works (architecture)
- it takes the input from the user and sends it to agent and then the agent starts to work !! 
- when any schedule are avaible the schedule.py file detects it from the DB and call the functions 
- scheduler py has 3 try to schedule the post each with 60 seconds gap so that api can recover.

Customization
- I or We can add multiple platforms to the app .

Development
- create  feature branches and open PRs for changes . 
- Keep changes small and provide tests for logic-heavy features

- Recommended: add integration tests for adapters that use sandbox/test credentials


Contributing
Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch: git checkout -b feat/my-feature
3. Commit your changes and open a PR
4. Fill the PR template with description and testing steps

Please adhere to the repository's code style and include tests where appropriate.

Security
If you discover a security vulnerability, please report it privately to me via email: sharadvyas132@gmail.com. Do not open an issue for security-sensitive reports.

Contact
- Maintainer: sharadvyas123
- GitHub: https://github.com/sharadvyas123
- Email: sharadvyas132@gmail.com

Acknowledgements
- Inspiration from many open-source prompt engineering examples and content automation tools.

FAQ
- Q: Which LLM providers does this support?
- A: The agent includes an LLM adapter interface — implement the provider-specific adapter for the LLM you want. We provide an example GOOGLE adapters.

- Q: Can I schedule posts?
- A: Scheduling is optional and depends on whether you enable a scheduler and provide a publishing adapter capable of scheduled posts.

