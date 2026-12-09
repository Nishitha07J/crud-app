# TaskFlow — FastAPI + React + PostgreSQL CRUD App

A full-stack CRUD application built with **FastAPI** (Python), **SQLAlchemy + PostgreSQL**, and **React** (Vite), with per-user **Workspace ID** isolation so every visitor gets their own private board without requiring login.

## Project Structure

- `backend/` — FastAPI REST API (`main.py`), SQLAlchemy models (`workspaces`, `items`), PostgreSQL connection via `DATABASE_URL`, and `pytest` suite (`tests/test_api.py`).
- `frontend/` — React + Vite SPA (`src/App.jsx`, `src/api.js`, `src/index.css`) that automatically creates/persists a unique `X-Workspace-Id` per browser (and syncs `?board=<id>` in the URL for sharing or bookmarking).

## PostgreSQL Setup

1. Create a database in PostgreSQL:
   ```sql
   CREATE DATABASE taskflow;
   ```
2. Copy `backend/.env.example` to `backend/.env` and set your PostgreSQL credentials:
   ```env
   DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/taskflow
   ```
   Tables (`workspaces` and `items`) are created automatically on first request.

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
.\.venv\Scripts\python.exe -m pytest -v
```
To run tests against a real PostgreSQL test database, set `TEST_DATABASE_URL` before running `pytest`.

## Deploying on Render

This repository includes a `render.yaml` Blueprint and multi-stage `Dockerfile`:

1. Push to GitHub (already connected at `https://github.com/Nishitha07J/crud-app`).
2. In the [Render Dashboard](https://dashboard.render.com/), click **New + → Blueprint** (or open `https://render.com/deploy?repo=https://github.com/Nishitha07J/crud-app`).
3. Select the `Nishitha07J/crud-app` repository and click **Deploy Blueprint**.
   Render will automatically create:
   - `taskflow-db` (managed PostgreSQL database)
   - `taskflow-app` (Docker web service serving both FastAPI and the built React SPA, wired to `DATABASE_URL`).
