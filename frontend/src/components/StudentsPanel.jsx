import React, { useCallback, useEffect, useState } from "react";
import { api, errorText } from "../api";

const inputCls = "w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white";
const EMPTY = { admission_number: "", full_name: "", class_name: "", parent_phone: "", parent_email: "" };

const TEMPLATE =
  "admission_number,full_name,class_name,parent_phone,parent_email\n" +
  "TTPS/2026/001,Example Child One,Primary 1,08012345678,parent@example.com\n";

export default function StudentsPanel() {
  const [students, setStudents] = useState([]);
  const [classes, setClasses] = useState([]);
  const [search, setSearch] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [message, setMessage] = useState(null); // { ok: bool, text: string }
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState(null);

  const load = useCallback(async (q = "") => {
    try {
      const [s, c] = await Promise.all([
        api.get("/admin/students", { params: { q: q || undefined, limit: 500 } }),
        api.get("/admin/classes"),
      ]);
      setStudents(s.data);
      setClasses(c.data);
    } catch (err) {
      setMessage({ ok: false, text: errorText(err, "Could not load students.") });
    }
  }, []);

  useEffect(() => {
    const t = setTimeout(() => load(search), 250); // wait for typing to pause
    return () => clearTimeout(t);
  }, [search, load]);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const addStudent = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await api.post("/admin/students", {
        ...form,
        parent_email: form.parent_email.trim() || null,
      });
      setMessage({ ok: true, text: `${form.full_name.trim()} added. The parent can now create an account with the admission number and phone number.` });
      setForm(EMPTY);
      load(search);
    } catch (err) {
      setMessage({ ok: false, text: errorText(err, "Could not add the student.") });
    } finally {
      setBusy(false);
    }
  };

  const uploadCsv = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true);
    setSummary(null);
    setMessage(null);
    const data = new FormData();
    data.append("file", file);
    try {
      const res = await api.post("/admin/students/bulk", data);
      setSummary(res.data);
      load(search);
    } catch (err) {
      setMessage({ ok: false, text: errorText(err, "CSV upload failed.") });
    } finally {
      setBusy(false);
    }
  };

  const downloadTemplate = () => {
    const url = URL.createObjectURL(new Blob([TEMPLATE], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "students_template.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <form onSubmit={addStudent} className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-slate-800">Add a student</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Admission number</label>
              <input className={inputCls} required value={form.admission_number} onChange={set("admission_number")} placeholder="e.g. TTPS/2026/001" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Child's full name</label>
              <input className={inputCls} required minLength={2} value={form.full_name} onChange={set("full_name")} />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Class</label>
              <input className={inputCls} required list="class-options" value={form.class_name} onChange={set("class_name")} placeholder="Pick or type a new class" />
              <datalist id="class-options">
                {classes.map((c) => <option key={c.id} value={c.name} />)}
              </datalist>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Parent phone number</label>
              <input className={inputCls} required minLength={7} value={form.parent_phone} onChange={set("parent_phone")} placeholder="08012345678" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-600 mb-1">Parent email (optional)</label>
              <input className={inputCls} type="email" value={form.parent_email} onChange={set("parent_email")} />
            </div>
          </div>
          <button type="submit" disabled={busy} className="bg-blue-700 hover:bg-blue-800 disabled:opacity-60 text-white text-sm font-semibold px-4 py-2 rounded-lg cursor-pointer">
            {busy ? "Saving..." : "Add student"}
          </button>
          {message && (
            <p className={`text-xs rounded-lg p-3 border ${message.ok ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-red-50 border-red-200 text-red-700"}`}>
              {message.text}
            </p>
          )}
        </form>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-slate-800">Upload many at once</h3>
          <p className="text-xs text-slate-500">
            Use a CSV with the columns admission_number, full_name, class_name, parent_phone and parent_email (optional). Students already on the list are skipped.
          </p>
          <button type="button" onClick={downloadTemplate} className="text-xs font-semibold text-blue-600 hover:underline cursor-pointer">
            Download the template
          </button>
          <label className={`block text-center text-sm font-semibold border-2 border-dashed border-slate-300 rounded-lg py-3 cursor-pointer hover:bg-slate-50 ${busy ? "opacity-60 pointer-events-none" : ""}`}>
            Choose CSV file
            <input type="file" accept=".csv,text/csv" onChange={uploadCsv} className="hidden" />
          </label>
          {summary && (
            <div className="text-xs bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
              <p><b>{summary.successful_inserts}</b> added, <b>{summary.skipped_duplicates}</b> skipped (already exist), {summary.total_rows} rows read.</p>
              {summary.errors.map((er, i) => <p key={i} className="text-red-700">{er}</p>)}
            </div>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-4 border-b border-slate-100">
          <span className="text-xs text-slate-500 font-medium">{students.length} student{students.length === 1 ? "" : "s"} shown</span>
          <input
            className="sm:w-72 px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
            placeholder="Search by name or admission number"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {students.length === 0 ? (
          <p className="p-10 text-center text-sm text-slate-400">No students yet. Add one above, or upload a CSV.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-600">
              <thead className="bg-slate-50 text-slate-500 text-xs uppercase font-semibold border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Admission No.</th>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Class</th>
                  <th className="px-4 py-3">Parent phone</th>
                  <th className="px-4 py-3">Parent account</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {students.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs">{s.admission_number}</td>
                    <td className="px-4 py-3 font-semibold text-slate-800">{s.full_name}</td>
                    <td className="px-4 py-3">{s.class_name}</td>
                    <td className="px-4 py-3">{s.parent_phone}</td>
                    <td className="px-4 py-3">
                      <span className={`text-[11px] font-bold px-2 py-0.5 rounded-md ${s.has_account ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>
                        {s.has_account ? "Registered" : "Not yet"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
