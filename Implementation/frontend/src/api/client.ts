// frontend/src/api/client.ts
import axios from "axios";

// Use relative URL for production (nginx proxies /api to backend)
// Use localhost:8000 for local development
const isDev = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
export const API_BASE_URL = isDev ? "http://localhost:8000" : "/api";

export const api = axios.create({
  baseURL: API_BASE_URL,
});
