# AskMamma — Chapter 6, VS Code (stage by stage)

**Official source:** https://github.com/PacktPublishing/AI-Agents-in-Practice/blob/main/Chapter%206/AIAgent.ipynb

This is a **modern-LangChain adaptation** of the book's AskMamma scenario. It is NOT a verbatim copy of the author's full notebook. The database initialization runs the author's own database-creation cell from the original notebook. The notebook is **downloaded automatically on your PC** when you run `setup_database.py`, so no separate manual download is required. An internet connection to GitHub is required for that first run. If GitHub is blocked, manually put the official `AIAgent.ipynb` here.

## One-time setup in VS Code (Windows, Conda installed)

Open this extracted folder in VS Code. In a conda-enabled terminal:

```cmd
conda create -n askmamma-clean -c conda-forge python=3.11 numpy faiss-cpu -y
conda activate askmamma-clean
python -m pip install -r requirements.txt
python -c "import numpy,faiss; print('NumPy/FAISS OK')"
copy .env.example .env
```

Open `.env` and enter your real Azure Foundry endpoint, **regenerated** key, and deployment name. Do not share `.env` or commit it to Git. Choose the `askmamma-clean` Python interpreter in VS Code.

## Learn and test one stage at a time

**Stage 1 — Model**, adapted from the book's first test cell:

```cmd
python step01_model.py
```

Expected: French translation of 'I love programming.' If this fails, **stop** and fix only this stage.

**Stage 2 — Original SQL dataset**. Download the official notebook automatically, run the author's database cell, then inspect its SQL toolkit:

```cmd
python setup_database.py
python step02_sql.py
```

Expected: 30 products, 10 suppliers, four SQL tools, sample prices. Supplier-to-product mapping may differ between runs because the author uses random assignments.

**Stage 3 onwards — only after stages 1 and 2 succeed:** `agent.py` currently contains the adapted agent core and optional RAG. We will enable and test later, deliberately. Do **not** run it yet. The author's LangSmith evaluation and Streamlit frontend are not implemented in this package.

## Source fidelity and deviations

The data-building cell is executed unchanged from the **official** `AIAgent.ipynb` downloaded to the project folder. The agent code uses current LangChain `create_agent` in place of the notebook's `AgentExecutor`; RAG uses the same FAISS + PDF strategy. The `ENABLE_RAG=0` switch isolates SQL from the book's PDF/embeddings portion during debugging. No fabricated product or supplier data is used. The author's PDF documents are **not included**; the RAG stage requires those files and an embedding deployment.

## Important

This ZIP does **not** embed the copyrighted full source notebook. `setup_database.py` fetches it directly from the author's official repository when needed. Full Azure calls, Windows installation, and PDF/RAG behavior must be verified on your computer. Never publish `.env` credentials.
