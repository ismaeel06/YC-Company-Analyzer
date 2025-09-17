# Goals Alignment Validator - File Documentation

## 📁 PROJECT STRUCTURE

```
GoalsAlignmentValidator/
├── main.py                          # Main entry point - 3 operational modes
├── requirements.txt                 # Python dependencies
├── ycombinator (2).csv             # Input data - Y Combinator company URLs
├── config/                         # Configuration files
├── agents/                         # AI agents (scraper + analyzer)  
├── pipeline/                       # Workflow orchestration
└── data/                          # Output data and reports
```

## 🚀 CORE FILES

### `main.py`
**Purpose**: Single entry point with 3 operational modes
- **Complete Mode**: Full pipeline (scrape → analyze → filter → output)
- **Scrape-Only Mode**: Data collection only (CSV + JSON output)
- **Test Mode**: End-to-end testing on 10 random companies
- **Config Check**: Validates configuration setup

### `requirements.txt`
**Purpose**: Python package dependencies
- Core libraries: `httpx`, `beautifulsoup4`, `openai`, `pandas`, `pydantic`
- Configuration: `pyyaml`, `python-dotenv`
- Async support: `asyncio` libraries

### `ycombinator (2).csv`
**Purpose**: Input data source
- Contains Y Combinator company URLs and basic metadata
- Used as source for company selection and scraping

## ⚙️ CONFIGURATION (`config/`)

### `company_goals.yaml`
**Purpose**: Defines your business objectives and vision
- Company vision, mission, values
- Target markets and customer segments  
- Products/services offered
- **Used by**: LLM analyzer to score alignment

### `filtering_criteria.yaml`
**Purpose**: Controls filtering and scoring logic
- **Threshold**: `min_alignment_score: 65` (companies ≥65 points included)
- **Scoring weights**: Vision (35%), Product (30%), Market (20%), Partnership (15%)
- **Quality filters**: Description length, website requirements
- **Used by**: Pipeline to filter final results

### `scraping_config.yaml`
**Purpose**: Web scraping behavior settings
- Rate limiting, timeouts, retry logic
- User agent strings, header configurations
- Error handling strategies
- **Used by**: YCCompanyScraper agent

### `api_keys.env`
**Purpose**: Secure API key storage
- OpenAI API key for LLM analysis
- Other service credentials
- **Used by**: GoalsAlignmentAgent

## 🤖 AI AGENTS (`agents/`)

### `scraper.py` → `YCCompanyScraper`
**Purpose**: Intelligent web scraping agent
- **3 extraction strategies**: BeautifulSoup selectors, fallback patterns, text mining
- **Data collected**: Company name, description, founders, links, batch info
- **Features**: Rate limiting, retry logic, concurrent processing
- **Output**: Structured JSON data for each company

### `alignment_agent.py` → `GoalsAlignmentAgent`  
**Purpose**: AI-powered business alignment analyzer
- **LLM Analysis**: Uses GPT-4 to score company alignment (0-100)
- **Criteria**: Vision match, product relevance, market overlap, partnership potential
- **Input**: Company data + your business goals
- **Output**: Alignment score + detailed reasoning

## 🔄 WORKFLOW ENGINE (`pipeline/`)

### `orchestrator.py` → `GoalsAlignmentPipeline`
**Purpose**: Coordinates the complete workflow
- **Workflow**: Load CSV → Scrape companies → Analyze alignment → Filter results → Generate outputs
- **Modes**: Full pipeline, scrape-only, with/without verification
- **Output generation**: Filtered CSV, detailed JSON, executive summary
- **Error handling**: Robust error recovery and logging

## 📊 OUTPUT DATA (`data/`)

### Generated Files (timestamped):
- **`scraped_data_YYYYMMDD_HHMMSS.json`**: Raw scraped company data
- **`company_data_YYYYMMDD_HHMMSS.csv`**: Business-ready CSV (scrape-only mode)  
- **`filtered_companies_YYYYMMDD_HHMMSS.csv`**: Final filtered results (≥65 score)
- **`alignment_analysis_YYYYMMDD_HHMMSS.json`**: Detailed LLM analysis results
- **`alignment_report_YYYYMMDD_HHMMSS.json`**: Executive summary with statistics

## 📋 DOCUMENTATION

### `README.md`
**Purpose**: Project overview and basic setup instructions

### `HOW_TO_RUN.md` 
**Purpose**: Step-by-step execution guide with examples

### `PROJECT_STRUCTURE.md`
**Purpose**: Technical architecture and component details

### `CLEAN_INTERFACE.md`
**Purpose**: New 3-mode interface documentation

## 🔧 DATA FLOW

```
1. main.py → Load ycombinator (2).csv
2. orchestrator.py → Coordinate workflow  
3. scraper.py → Extract company data from YC pages
4. alignment_agent.py → Score alignment using company_goals.yaml
5. orchestrator.py → Filter by filtering_criteria.yaml threshold
6. Generate outputs → Save to data/ directory
```

## 🎯 KEY INTEGRATIONS

- **OpenAI API**: Powers intelligent alignment analysis
- **Y Combinator**: Source of startup company data  
- **Configuration System**: YAML-based flexible setup
- **Async Processing**: Concurrent scraping for performance
- **Multi-format Output**: CSV (business), JSON (technical)

Each file has a specific, focused responsibility in the AI-powered startup analysis pipeline.