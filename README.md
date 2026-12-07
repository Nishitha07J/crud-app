# TaskFlow — FastAPI + React CRUD App

A full-stack CRUD application built with **FastAPI** (Python) and **React** (Vite).

## Project Structure

- `backend/` — FastAPI REST API (`main.py`), Pydantic validation, JSON file persistence (`data/items.json`), and `pytest` suite (`tests/test_api.py`).
- `frontend/` — React + Vite SPA (`src/App.jsx`, `src/api.js`, `src/index.css`) with create, read/search/filter/sort, inline status update, edit modal, and delete confirmation.

## Running in Development

### 1. Start the FastAPI backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```
API docs are available at `http://127.0.0.1:8000/docs`.

### 2. Start the React frontend
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173` in your browser (Vite proxies `/api/*` requests to port `8000`).

## Running Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```
