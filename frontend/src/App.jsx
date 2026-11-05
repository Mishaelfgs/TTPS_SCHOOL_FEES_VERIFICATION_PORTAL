import React, { useState, useEffect } from "react";
import axios from "axios";
import { 
  Building2, 
  Upload, 
  CheckCircle2, 
  Clock, 
  LogOut, 
  ShieldCheck, 
  UserCircle2, 
  Receipt,
  Printer,
  X,
  Lock,
  Eye,
  Layers
} from "lucide-react";

const API_BASE = "http://127.0.0.1:8000";

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("ttps_token") || "");
  const [userRole, setUserRole] = useState(localStorage.getItem("ttps_role") || "parent");

  const [isRegistering, setIsRegistering] = useState(false);
  const [isAdminLogin, setIsAdminLogin] = useState(false);
  const [childName, setChildName] = useState("");
  const [adminUser, setAdminUser] = useState("admin");
  const [regPhone, setRegPhone] = useState("");
  const [className, setClassName] = useState("Primary 1");
  const [termName, setTermName] = useState("First Term"); // Added term state for registration dropdown
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loading, setLoading] = useState(false);

  // Pre-defined dropdown options for class and term
  const availableClasses = [
    'Pre-Nursery',
    'Nursery 1',
    'Nursery 2',
    'Primary 1',
    'Primary 2',
    'Primary 3',
    'Primary 4',
    'Primary 5',
    'Primary 6',
      ];

  const availableTerms = [
    'First Term',
    'Second Term',
    'Third Term'
  ];

  const [balanceData, setBalanceData] = useState(null);
  const [balanceError, setBalanceError] = useState("");
  const [uploadAmount, setUploadAmount] = useState("");
  const [uploadRef, setUploadRef] = useState("");
  const [proofType, setProofType] = useState("BANK_RECEIPT");
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadStatus, setUploadStatus] = useState("");

  const [pendingQueue, setPendingQueue] = useState([]);
  const [allPaymentsHistory, setAllPaymentsHistory] = useState([]);
  const [bursarTab, setBursarTab] = useState("pending");
  const [activeReceipt, setActiveReceipt] = useState(null);
  const [previewImage, setPreviewImage] = useState(null);

  const fetchBalance = async (authToken) => {
    setBalanceError("");
    try {
      const res = await axios.get(`${API_BASE}/parent/balance`, {
        headers: { Authorization: `Bearer ${authToken}` },
      });
      setBalanceData(res.data);
    } catch (err) {
      console.error("Failed to load balance", err);
      setBalanceError(err.response?.data?.detail || "Failed to load student balance data.");
      if (err.response?.status === 401) handleLogout();
    }
  };

  const fetchBursarData = async () => {
    try {
      const pendingRes = await axios.get(`${API_BASE}/admin/payments/pending`);
      setPendingQueue(pendingRes.data);
      const historyRes = await axios.get(`${API_BASE}/admin/payments/history`);
      setAllPaymentsHistory(historyRes.data);
    } catch (err) {
      console.error("Failed to load bursar data", err);
    }
  };

  useEffect(() => {
    if (token && userRole === "parent") fetchBalance(token);
    if (token && userRole === "admin") fetchBursarData();
  }, [token, userRole]);

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setLoginError("");
    setLoading(true);

    try {
      if (isAdminLogin) {
        const res = await axios.post(`${API_BASE}/admin/login`, {
          username: adminUser.trim(),
          password: password.trim()
        });
        const jwtToken = res.data.access_token;
        setToken(jwtToken);
        setUserRole("admin");
        localStorage.setItem("ttps_token", jwtToken);
        localStorage.setItem("ttps_role", "admin");
      } else {
        const res = await axios.post(`${API_BASE}/parent/login`, {
          child_name: childName.trim(),
          password: password.trim()
        });
        const jwtToken = res.data.access_token;
        setToken(jwtToken);
        setUserRole("parent");
        localStorage.setItem("ttps_token", jwtToken);
        localStorage.setItem("ttps_role", "parent");
        await fetchBalance(jwtToken);
      }
    } catch (err) {
      console.error("Login failure:", err);
      const detail = err.response?.data?.detail;
      setLoginError(typeof detail === "string" ? detail : "Invalid credentials.");
    } finally {
      setLoading(false);
    }
  };

  const handleRegisterSubmit = async (e) => {
    e.preventDefault();
    setLoginError("");
    setLoading(true);

    try {
      await axios.post(`${API_BASE}/parent/register`, {
        child_name: childName.trim(),
        parent_phone: regPhone.trim(),
        class_name: className.trim(),
        term_name: termName.trim(), // Sent along to register term choice
        password: password.trim()
      });
      setLoginError("Account created successfully! Please sign in.");
      setIsRegistering(false);
      setPassword("");
    } catch (err) {
      console.error("Registration failure:", err);
      const detail = err.response?.data?.detail;
      setLoginError(typeof detail === "string" ? detail : "Registration failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    setToken("");
    setUserRole("parent");
    setBalanceData(null);
    setBalanceError("");
    localStorage.removeItem("ttps_token");
    localStorage.removeItem("ttps_role");
  };

  const handleUploadReceipt = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      alert("Please select a file to upload.");
      return;
    }

    const data = new FormData();
    data.append("amount", uploadAmount);
    data.append("proof_type", proofType);
    if (uploadRef) data.append("bank_reference", uploadRef);
    data.append("file", selectedFile);

    try {
      setUploadStatus("Uploading proof...");
      const res = await axios.post(`${API_BASE}/parent/upload-receipt`, data, {
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "multipart/form-data",
        },
      });
      setUploadStatus(res.data.ai_warning ? `Uploaded with notice: ${res.data.ai_warning}` : "Uploaded successfully! Waiting for bursar approval.");
      setUploadAmount("");
      setUploadRef("");
      setSelectedFile(null);
      fetchBalance(token);
    } catch (err) {
      setUploadStatus(`Error: ${err.response?.data?.detail || "Upload failed"}`);
    }
  };

  const handleVerify = async (paymentId) => {
    try {
      await axios.post(`${API_BASE}/admin/payments/${paymentId}/verify`);
      fetchBursarData();
    } catch (err) {
      alert("Verification failed");
    }
  };

  const handleReject = async (paymentId) => {
    const reason = prompt("Enter rejection reason:");
    if (!reason) return;
    try {
      await axios.post(`${API_BASE}/admin/payments/${paymentId}/reject?reason=${encodeURIComponent(reason)}`);
      fetchBursarData();
    } catch (err) {
      alert("Rejection failed");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col relative">
      {/* Header */}
      <header className="bg-blue-900 text-white shadow-md print:hidden z-10">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <Building2 className="w-7 h-7 text-amber-400" />
            <div>
              <h1 className="font-bold text-lg leading-tight">Tender Treasures Private School</h1>
              <p className="text-xs text-blue-200">Fee Management & Verification Portal</p>
            </div>
          </div>

          <div className="flex items-center space-x-4">
            {token && userRole === "parent" && balanceData && (
              <div className="hidden md:flex items-center gap-2 bg-blue-950 px-3 py-1.5 rounded-lg border border-blue-800 text-xs">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                <span className="text-blue-200">Logged in for:</span>
                <span className="font-bold text-white">{balanceData.full_name}</span>
              </div>
            )}

            {token && userRole === "admin" && (
              <div className="hidden md:flex items-center gap-2 bg-amber-950 px-3 py-1.5 rounded-lg border border-amber-800 text-xs text-amber-300">
                <ShieldCheck className="w-4 h-4" />
                <span className="font-bold">Bursar / Admin Session</span>
              </div>
            )}

            {token && (
              <button
                type="button"
                onClick={handleLogout}
                className="p-2 bg-blue-950 hover:bg-blue-800 rounded-lg text-blue-100 hover:text-white transition cursor-pointer flex items-center gap-1.5 text-xs font-semibold"
                title="Log Out"
              >
                <LogOut className="w-4 h-4" />
                <span>Logout</span>
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 py-8 flex-1 w-full print:hidden z-10">
        {!token ? (
          <div className="max-w-md mx-auto mt-10 bg-white rounded-2xl shadow-lg border border-slate-200 p-8 relative z-20">
            <div className="text-center mb-6">
              <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mx-auto mb-3">
                {isAdminLogin ? <Lock className="w-6 h-6 text-amber-600" /> : <UserCircle2 className="w-7 h-7" />}
              </div>
              <h2 className="text-xl font-bold text-slate-800">
                {isAdminLogin ? "Bursar Portal Login" : isRegistering ? "Create Parent Account" : "Parent Portal Login"}
              </h2>
            </div>

            {loginError && (
              <div className={`text-xs rounded-lg p-3 mb-4 border ${
                loginError.includes("successfully") || loginError.includes("registered")
                  ? "bg-emerald-50 border-emerald-200 text-emerald-700" 
                  : "bg-red-50 border-red-200 text-red-700"
              }`}>
                {loginError}
              </div>
            )}

            {isAdminLogin ? (
              <form onSubmit={handleLoginSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Admin Username</label>
                  <input
                    type="text"
                    required
                    value={adminUser}
                    onChange={(e) => setAdminUser(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Password</label>
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2.5 bg-amber-600 hover:bg-amber-700 text-white font-medium rounded-lg text-sm shadow cursor-pointer"
                >
                  {loading ? "Authenticating..." : "Sign In as Bursar"}
                </button>
                <div className="text-center pt-3 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={() => { setIsAdminLogin(false); setLoginError(""); }}
                    className="text-xs text-blue-600 hover:underline font-medium cursor-pointer"
                  >
                    ← Back to Parent Portal Login
                  </button>
                </div>
              </form>
            ) : !isRegistering ? (
              <form onSubmit={handleLoginSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Child's Full Name</label>
                  <input
                    type="text"
                    required
                    value={childName}
                    onChange={(e) => setChildName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Password</label>
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg text-sm shadow cursor-pointer"
                >
                  {loading ? "Signing in..." : "Sign In to Portal"}
                </button>
                <div className="flex justify-between items-center pt-2 text-xs">
                  <button
                    type="button"
                    onClick={() => { setIsRegistering(true); setLoginError(""); }}
                    className="text-blue-600 hover:underline font-medium cursor-pointer"
                  >
                    Create Parent Account
                  </button>
                  <button
                    type="button"
                    onClick={() => { setIsAdminLogin(true); setLoginError(""); }}
                    className="text-amber-700 hover:underline font-semibold cursor-pointer"
                  >
                    Bursar Login →
                  </button>
                </div>
              </form>
            ) : (
              <form onSubmit={handleRegisterSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Child's Full Name</label>
                  <input
                    type="text"
                    required
                    value={childName}
                    onChange={(e) => setChildName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Parent Phone Number</label>
                  <input
                    type="text"
                    required
                    value={regPhone}
                    onChange={(e) => setRegPhone(e.target.value)}
                    placeholder="e.g. 08012345678"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>

                {/* Class Dropdown */}
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Class</label>
                  <select
                    value={className}
                    onChange={(e) => setClassName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  >
                    {availableClasses.map((cls, idx) => (
                      <option key={idx} value={cls}>{cls}</option>
                    ))}
                  </select>
                </div>

                {/* Term Dropdown */}
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Term</label>
                  <select
                    value={termName}
                    onChange={(e) => setTermName(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  >
                    {availableTerms.map((term, idx) => (
                      <option key={idx} value={term}>{term}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Create Password</label>
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white font-medium rounded-lg text-sm shadow cursor-pointer"
                >
                  {loading ? "Creating Account..." : "Register Account"}
                </button>
                <div className="text-center pt-2">
                  <button
                    type="button"
                    onClick={() => { setIsRegistering(false); setLoginError(""); }}
                    className="text-xs text-blue-600 hover:underline font-medium cursor-pointer"
                  >
                    Already have an account? Sign In
                  </button>
                </div>
              </form>
            )}
          </div>
        ) : userRole === "parent" ? (
          <div className="space-y-6">
            {balanceError ? (
              <div className="bg-red-50 border border-red-200 text-red-700 p-6 rounded-xl text-center">
                <p className="font-bold text-sm">Could not load dashboard data</p>
                <p className="text-xs mt-1">{balanceError}</p>
                <button 
                  onClick={() => fetchBalance(token)}
                  className="mt-4 px-4 py-2 bg-red-600 text-white rounded-lg text-xs font-semibold hover:bg-red-700 transition"
                >
                  Retry
                </button>
              </div>
            ) : balanceData ? (
              <>
                <div className="bg-white rounded-xl border border-slate-200 p-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4 shadow-sm">
                  <div>
                    <span className="text-xs uppercase font-bold tracking-wider text-blue-600 bg-blue-50 px-2.5 py-1 rounded-md">
                      {balanceData.session_year} — {balanceData.current_term}
                    </span>
                    <h2 className="text-2xl font-black text-slate-800 mt-2 flex items-center gap-2">
                      <span>Portal for:</span> 
                      <span className="text-blue-900 underline decoration-blue-300 underline-offset-4">{balanceData.full_name}</span>
                    </h2>
                    <p className="text-sm text-slate-500 mt-1">
                      Class: <span className="font-semibold text-slate-700">{balanceData.class_name}</span>
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-slate-500">Total Term Fee</p>
                    <p className="text-2xl font-black text-slate-800 mt-1">
                      ₦{Number(balanceData.total_term_fee).toLocaleString()}
                    </p>
                  </div>
                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-emerald-600 flex items-center gap-1">
                      <CheckCircle2 className="w-4 h-4" /> Total Verified Paid
                    </p>
                    <p className="text-2xl font-black text-emerald-600 mt-1">
                      ₦{Number(balanceData.total_verified_paid).toLocaleString()}
                    </p>
                  </div>
                  <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                    <p className="text-xs font-medium text-amber-600 flex items-center gap-1">
                      <Clock className="w-4 h-4" /> Outstanding Balance
                    </p>
                    <p className="text-2xl font-black text-amber-600 mt-1">
                      ₦{Number(balanceData.outstanding_balance).toLocaleString()}
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
                    <div className="flex items-center gap-2 mb-4">
                      <Upload className="w-5 h-5 text-blue-600" />
                      <h3 className="font-bold text-slate-800">Submit Payment Proof</h3>
                    </div>

                    {uploadStatus && (
                      <div className="mb-4 text-xs font-medium p-3 rounded-lg bg-blue-50 text-blue-800 border border-blue-200">
                        {uploadStatus}
                      </div>
                    )}

                    <form onSubmit={handleUploadReceipt} className="space-y-4">
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">Amount Paid (₦)</label>
                        <input
                          type="number"
                          required
                          value={uploadAmount}
                          onChange={(e) => setUploadAmount(e.target.value)}
                          placeholder="75000"
                          className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">Bank Reference / Session ID</label>
                        <input
                          type="text"
                          value={uploadRef}
                          onChange={(e) => setUploadRef(e.target.value)}
                          placeholder="e.g. GTB-REF-109282910"
                          className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">Proof Type</label>
                        <select
                          value={proofType}
                          onChange={(e) => setProofType(e.target.value)}
                          className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
                        >
                          <option value="BANK_RECEIPT">Bank Transfer Receipt (PDF / Image)</option>
                          <option value="SMS_SCREENSHOT">SMS Debit Alert Screenshot</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-600 mb-1">Upload File</label>
                        <input
                          type="file"
                          required
                          accept="image/*,.pdf"
                          onChange={(e) => setSelectedFile(e.target.files[0])}
                          className="w-full text-xs text-slate-500 file:mr-3 file:py-2 file:px-4 file:rounded-lg file:bg-blue-50 file:text-blue-700 cursor-pointer"
                        />
                      </div>
                      <button
                        type="submit"
                        className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg text-sm shadow cursor-pointer"
                      >
                        Upload & Submit for Verification
                      </button>
                    </form>
                  </div>

                  <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
                    <div className="flex items-center gap-2 mb-4">
                      <Receipt className="w-5 h-5 text-blue-600" />
                      <h3 className="font-bold text-slate-800">Payment Transactions</h3>
                    </div>

                    {(!balanceData?.recent_payments || balanceData.recent_payments.length === 0) ? (
                      <div className="text-center py-10 text-slate-400 text-sm">
                        No payments submitted yet this term.
                      </div>
                    ) : (
                      <div className="space-y-3">
                        {balanceData.recent_payments.map((p) => (
                          <div key={p.id} className="border border-slate-100 rounded-lg p-3 bg-slate-50 flex justify-between items-center">
                            <div>
                              <div className="flex items-center gap-2">
                                <span className="font-bold text-slate-800 text-sm">
                                  ₦{Number(p.amount_paid).toLocaleString()}
                                </span>
                                <span
                                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                                    p.status === "VERIFIED"
                                      ? "bg-emerald-100 text-emerald-700"
                                      : p.status === "REJECTED"
                                      ? "bg-red-100 text-red-700"
                                      : "bg-amber-100 text-amber-700"
                                  }`}
                                >
                                  {p.status}
                                </span>
                              </div>
                              <p className="text-xs text-slate-400 mt-0.5">
                                {p.receipt_number || (p.bank_reference ? `Ref: ${p.bank_reference}` : "Pending Verification")}
                              </p>

                              {p.status === "REJECTED" && p.admin_notes && (
                                <div className="mt-1 text-xs bg-red-50 border border-red-200 text-red-700 px-2 py-1 rounded-md font-medium">
                                  <span>Reason: {p.admin_notes}</span>
                                </div>
                              )}
                            </div>

                            <div className="flex items-center gap-3">
                              <span className="text-xs text-slate-400">
                                {new Date(p.created_at).toLocaleDateString()}
                              </span>
                              {p.status === "VERIFIED" && (
                                <button
                                  type="button"
                                  onClick={() => setActiveReceipt(p)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold bg-white border border-blue-200 text-blue-700 rounded-lg hover:bg-blue-50 cursor-pointer"
                                >
                                  <Printer className="w-3.5 h-3.5" />
                                  Receipt
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </>
            ) : (
              <div className="text-center py-20 text-slate-400 text-sm">
                Loading dashboard data...
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-6">
            <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
              <div>
                <h2 className="text-xl font-bold text-slate-800">Bursar Management Portal</h2>
                <p className="text-xs text-slate-500">Track payment instances, AI scan alerts, and fee clearance status</p>
              </div>
              <div className="flex items-center gap-2 bg-slate-100 p-1 rounded-lg text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => setBursarTab("pending")}
                  className={`px-3 py-1.5 rounded-md transition cursor-pointer ${
                    bursarTab === "pending" ? "bg-white text-blue-900 shadow" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Pending Queue ({pendingQueue.length})
                </button>
                <button
                  type="button"
                  onClick={() => setBursarTab("history")}
                  className={`px-3 py-1.5 rounded-md transition cursor-pointer ${
                    bursarTab === "history" ? "bg-white text-blue-900 shadow" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  All Payment Instances & Clearance Log
                </button>
              </div>
            </div>

            {bursarTab === "pending" ? (
              pendingQueue.length === 0 ? (
                <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-400">
                  <ShieldCheck className="w-12 h-12 text-emerald-500 mx-auto mb-2 opacity-50" />
                  <p className="text-sm">All student payment receipts have been verified! No pending items.</p>
                </div>
              ) : (
                <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
                  <table className="w-full text-left text-sm text-slate-600">
                    <thead className="bg-slate-50 text-slate-500 text-xs uppercase font-semibold border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-3">Student & Class</th>
                        <th className="px-4 py-3">Term Fee</th>
                        <th className="px-4 py-3">Claimed Amt</th>
                        <th className="px-4 py-3 text-amber-700">Balance After</th>
                        <th className="px-4 py-3">Fee Status</th>
                        <th className="px-4 py-3">Proof</th>
                        <th className="px-4 py-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {pendingQueue.map((item) => (
                        <tr key={item.payment_id} className="hover:bg-slate-50">
                          <td className="px-4 py-4">
                            <p className="font-bold text-slate-800">{item.student_name}</p>
                            <p className="text-xs text-slate-400">{item.class_name}</p>
                            
                            {item.admin_notes && (
                              <div className="mt-1.5 inline-flex items-center gap-1 bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold px-2 py-0.5 rounded-md">
                                <span>{item.admin_notes}</span>
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-4 font-semibold text-slate-700">₦{Number(item.term_fee).toLocaleString()}</td>
                          <td className="px-4 py-4 font-bold text-blue-900">₦{Number(item.amount_paid).toLocaleString()}</td>
                          <td className="px-4 py-4 font-black text-amber-600">₦{Number(item.outstanding_balance).toLocaleString()}</td>
                          <td className="px-4 py-4">
                            <span className={`text-[10px] font-bold px-2.5 py-1 rounded-full uppercase tracking-wider ${
                              item.outstanding_balance <= 0 ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"
                            }`}>
                              {item.outstanding_balance <= 0 ? "Fee Cleared" : "Balance Due"}
                            </span>
                          </td>
                          <td className="px-4 py-4">
                            <button
                              type="button"
                              onClick={() => setPreviewImage(item.proof_file_url)}
                              className="inline-flex items-center gap-1 text-xs text-blue-700 font-semibold bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200 cursor-pointer"
                            >
                              <Eye className="w-3.5 h-3.5" /> View
                            </button>
                          </td>
                          <td className="px-4 py-4 text-right space-x-2">
                            <button
                              type="button"
                              onClick={() => handleReject(item.payment_id)}
                              className="px-2.5 py-1 text-xs font-medium text-red-600 hover:bg-red-50 rounded cursor-pointer"
                            >
                              Reject
                            </button>
                            <button
                              type="button"
                              onClick={() => handleVerify(item.payment_id)}
                              className="px-3 py-1 text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white rounded shadow-sm cursor-pointer"
                            >
                              Approve
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            ) : (
              <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
                <div className="p-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Layers className="w-5 h-5 text-blue-600" />
                    <h3 className="font-bold text-slate-800 text-sm">Every Payment Instance & Balance Log</h3>
                  </div>
                  <span className="text-xs text-slate-500 font-medium">Total Transactions Logged: {allPaymentsHistory.length}</span>
                </div>
                {allPaymentsHistory.length === 0 ? (
                  <div className="p-12 text-center text-slate-400 text-sm">No payment records found in the database.</div>
                ) : (
                  <table className="w-full text-left text-sm text-slate-600">
                    <thead className="bg-slate-50/50 text-slate-500 text-xs uppercase font-semibold border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-3">Student Name</th>
                        <th className="px-4 py-3">Class</th>
                        <th className="px-4 py-3">Instance Amount Paid</th>
                        <th className="px-4 py-3 text-amber-700">Balance After Payment</th>
                        <th className="px-4 py-3">Clearance Status</th>
                        <th className="px-4 py-3">Timestamp</th>
                        <th className="px-4 py-3 text-right">Approval Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {allPaymentsHistory.map((item) => (
                        <tr key={item.payment_id} className="hover:bg-slate-50">
                          <td className="px-4 py-4 font-bold text-slate-800">{item.student_name}</td>
                          <td className="px-4 py-4 text-xs font-semibold text-blue-600 bg-blue-50/50 px-2 py-1 rounded w-max">
                            {item.class_name}
                          </td>
                          <td className="px-4 py-4 font-bold text-blue-900">₦{Number(item.amount_paid).toLocaleString()}</td>
                          <td className="px-4 py-4 font-black text-amber-600">₦{Number(item.balance_after).toLocaleString()}</td>
                          <td className="px-4 py-4">
                            <span className={`text-[10px] font-bold px-2 py-1 rounded-full uppercase tracking-wider ${
                              item.is_cleared ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"
                            }`}>
                              {item.is_cleared ? "Fee Cleared" : "Balance Due"}
                            </span>
                          </td>
                          <td className="px-4 py-4 text-xs text-slate-500 font-mono">
                            {item.created_at ? new Date(item.created_at).toLocaleString() : "N/A"}
                          </td>
                          <td className="px-4 py-4 text-right">
                            <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                              item.status === "VERIFIED" ? "bg-emerald-100 text-emerald-700" :
                              item.status === "REJECTED" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-700"
                            }`}>
                              {item.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}
          </div>
        )}
      </main>

      {/* Preview Modal */}
      {previewImage && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white max-w-3xl w-full rounded-2xl overflow-hidden shadow-2xl border border-slate-200">
            <div className="bg-slate-900 px-6 py-3 flex justify-between items-center text-white">
              <span className="text-xs font-semibold uppercase tracking-wider">Payment Proof Inspection</span>
              <button onClick={() => setPreviewImage(null)} className="p-1 text-slate-300 hover:text-white cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 bg-slate-950 flex justify-center items-center max-h-[75vh] overflow-auto">
              <img src={previewImage} alt="Payment Proof" className="max-w-full rounded-lg shadow border border-slate-800" />
            </div>
          </div>
        </div>
      )}

      {/* Receipt Modal */}
      {activeReceipt && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white w-full max-w-2xl rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
            <div className="bg-slate-100 px-6 py-3 border-b border-slate-200 flex justify-between items-center print:hidden">
              <span className="text-xs font-semibold text-slate-600 uppercase tracking-wider">
                Official School Receipt Preview
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg shadow cursor-pointer"
                >
                  <Printer className="w-4 h-4" /> Print / Save PDF
                </button>
                <button
                  type="button"
                  onClick={() => setActiveReceipt(null)}
                  className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-200 cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="p-8 text-slate-800">
              <div className="border-b-2 border-blue-900 pb-5 mb-6 flex justify-between items-start">
                <div>
                  <h2 className="text-2xl font-black tracking-tight text-blue-950">
                    TENDER TREASURES PRIVATE SCHOOL
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Excellence & Moral Upbringing • Official Tuition & Fees Receipt
                  </p>
                </div>
                <div className="text-right">
                  <span className="inline-block bg-emerald-50 border border-emerald-300 text-emerald-700 text-xs font-bold px-3 py-1 rounded-md uppercase">
                    Payment Verified
                  </span>
                  <p className="text-xs font-mono font-bold text-slate-700 mt-2">
                    {activeReceipt.receipt_number}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 text-xs bg-slate-50 p-4 rounded-xl border border-slate-100 mb-6">
                <div>
                  <p className="text-slate-400">Student Name</p>
                  <p className="font-bold text-slate-800 text-sm">{balanceData?.full_name}</p>
                </div>
                <div>
                  <p className="text-slate-400">Class & Term</p>
                  <p className="font-semibold text-slate-700">
                    {balanceData?.class_name} — {balanceData?.current_term} ({balanceData?.session_year})
                  </p>
                </div>
              </div>

              <table className="w-full text-left text-xs mb-6 border border-slate-200 rounded-lg overflow-hidden">
                <thead className="bg-slate-100 text-slate-600 font-bold uppercase">
                  <tr>
                    <th className="p-3">Description</th>
                    <th className="p-3">Reference</th>
                    <th className="p-3 text-right">Amount Paid</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  <tr>
                    <td className="p-3 font-medium">Tuition & Term Fees Installment</td>
                    <td className="p-3 font-mono text-slate-500">{activeReceipt.bank_reference || "Bank Transfer"}</td>
                    <td className="p-3 text-right font-bold text-sm text-slate-900">
                      ₦{Number(activeReceipt.amount_paid).toLocaleString()}
                    </td>
                  </tr>
                </tbody>
              </table>

              <div className="flex justify-end mb-8">
                <div className="w-64 space-y-1.5 text-xs text-right">
                  <div className="flex justify-between text-slate-500">
                    <span>Total Term Bill:</span>
                    <span className="font-semibold text-slate-800">₦{Number(balanceData?.total_term_fee).toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between text-emerald-600 font-medium">
                    <span>Cumulative Paid:</span>
                    <span>₦{Number(balanceData?.total_verified_paid).toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between pt-2 border-t border-slate-200 font-bold text-slate-800">
                    <span>Balance Remaining:</span>
                    <span className="text-amber-600">₦{Number(balanceData?.outstanding_balance).toLocaleString()}</span>
                  </div>
                </div>
              </div>

              <div className="pt-6 border-t border-slate-200 flex justify-between items-end text-xs text-slate-500">
                <div>
                  <p className="font-mono text-[10px]">Generated electronically by TTPS Portal</p>
                </div>
                <div className="text-center relative">
                  <div className="absolute -top-12 -left-16 border-2 border-dashed border-red-500/60 text-red-600/70 font-black text-[10px] px-3 py-1 rounded-full uppercase tracking-widest rotate-[-12deg] pointer-events-none select-none">
                    T.T.P.S Verified & Paid
                  </div>
                  <div className="w-40 border-b border-dashed border-slate-400 mb-1"></div>
                  <p className="font-semibold text-slate-700">Bursar's Office & Signature</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}