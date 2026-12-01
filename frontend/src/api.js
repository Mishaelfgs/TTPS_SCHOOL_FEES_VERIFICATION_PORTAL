import axios from "axios";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

// One axios client: attaches the saved token to every request, and signs the user out if it expires.
export const api = axios.create({ baseURL: API_BASE });
api.interceptors.request.use((config) => {
  const saved = localStorage.getItem("ttps_token");
  if (saved) config.headers.Authorization = `Bearer ${saved}`;
  return config;
});
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const isLogin = err.config?.url?.includes("/login");
    if (err.response?.status === 401 && !isLogin && localStorage.getItem("ttps_token")) {
      localStorage.removeItem("ttps_token");
      localStorage.removeItem("ttps_role");
      window.location.reload();
    }
    return Promise.reject(err);
  }
);

// Turns FastAPI errors (string, or a list of validation problems) into readable text.
export const errorText = (err, fallback) => {
  const detail = err.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
  return detail?.message || fallback;
};
