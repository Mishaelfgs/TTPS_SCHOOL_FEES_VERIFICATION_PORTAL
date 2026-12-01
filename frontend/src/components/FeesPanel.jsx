import React, { useCallback, useEffect, useState } from "react";
import { api, errorText } from "../api";

const inputCls = "px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white";
const TERM_NAMES = ["First Term", "Second Term", "Third Term"];

export default function FeesPanel() {
  const [terms, setTerms] = useState([]);
  const [classes, setClasses] = useState([]);
  const [fees, setFees] = useState([]);
  const [termId, setTermId] = useState(null);
  const [draft, setDraft] = useState({}); // class name -> text typed in the box
  const [newTerm, setNewTerm] = useState({ session_year: "", term_name: TERM_NAMES[0], is_active: true });
  const [newClass, setNewClass] = useState("");
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  const say = (ok, text) => setMessage({ ok, text });

  const loadTerms = useCallback(async () => {
    const res = await api.get("/admin/terms");
    setTerms(res.data);
    setTermId((current) => current ?? (res.data.find((t) => t.is_active) || res.data[0])?.id ?? null);
  }, []);

  const loadFees = useCallback(async (id) => {
    if (!id) return;
    const [c, f] = await Promise.all([api.get("/admin/classes"), api.get("/admin/fees", { params: { term_id: id } })]);
    setClasses(c.data);
    setFees(f.data);
    const next = {};
    f.data.filter((x) => x.purpose === "SCHOOL_FEES").forEach((x) => (next[x.class_name] = String(x.amount)));
    setDraft(next);
  }, []);

  useEffect(() => {
    loadTerms().catch((err) => say(false, errorText(err, "Could not load terms.")));
  }, [loadTerms]);

  useEffect(() => {
    loadFees(termId).catch((err) => say(false, errorText(err, "Could not load fees.")));
  }, [termId, loadFees]);

  const savedFor = (className) => fees.find((f) => f.class_name === className && f.purpose === "SCHOOL_FEES");

  const dirtyClasses = classes.filter((c) => {
    const typed = (draft[c.name] ?? "").trim();
    const saved = savedFor(c.name);
    return saved ? typed !== String(saved.amount) : typed !== "";
  });

  const saveAll = async () => {
    setBusy(true);
    setMessage(null);
    let saved = 0;
    try {
      for (const c of dirtyClasses) {
        const typed = (draft[c.name] ?? "").trim().replace(/,/g, "");
        const existing = savedFor(c.name);
        if (typed === "") {
          if (existing) await api.delete(`/admin/fees/${existing.id}`);
        } else {
          const amount = Number(typed);
          if (!Number.isFinite(amount) || amount < 0) throw new Error(`"${typed}" is not a valid amount for ${c.name}.`);
          await api.put("/admin/fees", { class_name: c.name, term_id: termId, purpose: "SCHOOL_FEES", amount });
        }
        saved += 1;
      }
      await loadFees(termId);
      say(true, `${saved} fee${saved === 1 ? "" : "s"} saved.`);
    } catch (err) {
      say(false, err.response ? errorText(err, "Could not save fees.") : err.message);
    } finally {
      setBusy(false);
    }
  };

  const addClass = async (e) => {
    e.preventDefault();
    try {
      await api.post("/admin/classes", { name: newClass });
      setNewClass("");
      await loadFees(termId);
      say(true, "Class added. Enter its fee below.");
    } catch (err) {
      say(false, errorText(err, "Could not add the class."));
    }
  };

  const addTerm = async (e) => {
    e.preventDefault();
    try {
      const res = await api.post("/admin/terms", newTerm);
      setNewTerm({ ...newTerm, session_year: "" });
      setTermId(res.data.id);
      await loadTerms();
      say(true, "Term created. Set its fees below. Fees are per term, so they start empty.");
    } catch (err) {
      say(false, errorText(err, "Could not create the term."));
    }
  };

  const activate = async (id) => {
    if (!window.confirm("Make this the active term? Parents will see this term's fees and new payments will be recorded against it.")) return;
    try {
      const res = await api.post(`/admin/terms/${id}/activate`);
      await loadTerms();
      say(true, res.data.message);
    } catch (err) {
      say(false, errorText(err, "Could not change the term."));
    }
  };

  const term = terms.find((t) => t.id === termId);

  return (
    <div className="space-y-6">
      {message && (
        <p className={`text-xs rounded-lg p-3 border ${message.ok ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-red-50 border-red-200 text-red-700"}`}>
          {message.text}
        </p>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <h3 className="text-sm font-bold text-slate-800">Terms</h3>
        <div className="flex flex-wrap gap-2">
          {terms.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTermId(t.id)}
              className={`text-xs font-semibold px-3 py-1.5 rounded-lg border cursor-pointer ${
                t.id === termId ? "bg-blue-600 text-white border-blue-600" : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {t.term_name} {t.session_year}
              {t.is_active && <span className="ml-1.5 text-[10px] bg-emerald-100 text-emerald-700 px-1.5 py-0.5 rounded">ACTIVE</span>}
            </button>
          ))}
        </div>
        {term && !term.is_active && (
          <button type="button" onClick={() => activate(term.id)} className="text-xs font-semibold text-blue-600 hover:underline cursor-pointer">
            Make {term.term_name} {term.session_year} the active term
          </button>
        )}
        <form onSubmit={addTerm} className="flex flex-wrap items-end gap-3 pt-3 border-t border-slate-100">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Session</label>
            <input className={inputCls} required placeholder="2026/2027" value={newTerm.session_year} onChange={(e) => setNewTerm({ ...newTerm, session_year: e.target.value })} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Term</label>
            <select className={inputCls} value={newTerm.term_name} onChange={(e) => setNewTerm({ ...newTerm, term_name: e.target.value })}>
              {TERM_NAMES.map((n) => <option key={n}>{n}</option>)}
            </select>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600 pb-2">
            <input type="checkbox" checked={newTerm.is_active} onChange={(e) => setNewTerm({ ...newTerm, is_active: e.target.checked })} />
            Make it the active term
          </label>
          <button type="submit" className="bg-slate-800 hover:bg-slate-900 text-white text-sm font-semibold px-4 py-2 rounded-lg cursor-pointer">Add term</button>
        </form>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-5 border-b border-slate-100">
          <div>
            <h3 className="text-sm font-bold text-slate-800">School fees per class{term ? `: ${term.term_name} ${term.session_year}` : ""}</h3>
            <p className="text-xs text-slate-500">Leave a box empty if that class has no fee set yet. Books, uniform and sportswear are paid as entered by the parent and don't need a fee here.</p>
          </div>
          <button
            type="button"
            onClick={saveAll}
            disabled={busy || dirtyClasses.length === 0}
            className="bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-sm font-semibold px-4 py-2 rounded-lg cursor-pointer whitespace-nowrap"
          >
            {busy ? "Saving..." : dirtyClasses.length ? `Save ${dirtyClasses.length} change${dirtyClasses.length === 1 ? "" : "s"}` : "No changes"}
          </button>
        </div>

        {classes.length === 0 ? (
          <p className="p-10 text-center text-sm text-slate-400">No classes yet. Add one below, or add a student (which creates their class).</p>
        ) : (
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-50 text-slate-500 text-xs uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">Class</th>
                <th className="px-5 py-3">Students</th>
                <th className="px-5 py-3">Term fee (₦)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {classes.map((c) => (
                <tr key={c.id}>
                  <td className="px-5 py-3 font-semibold text-slate-800">{c.name}</td>
                  <td className="px-5 py-3">{c.student_count}</td>
                  <td className="px-5 py-3">
                    <input
                      className={`${inputCls} w-44`}
                      inputMode="decimal"
                      placeholder="Not set"
                      value={draft[c.name] ?? ""}
                      onChange={(e) => setDraft({ ...draft, [c.name]: e.target.value })}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        <form onSubmit={addClass} className="flex items-end gap-3 p-5 border-t border-slate-100">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Add a class</label>
            <input className={inputCls} required maxLength={50} placeholder="e.g. Nursery 2" value={newClass} onChange={(e) => setNewClass(e.target.value)} />
          </div>
          <button type="submit" className="bg-slate-800 hover:bg-slate-900 text-white text-sm font-semibold px-4 py-2 rounded-lg cursor-pointer">Add class</button>
        </form>
      </div>
    </div>
  );
}
