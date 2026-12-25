"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { apiFetch, setAuthSession } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [isSignup, setIsSignup] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const path = isSignup ? "/auth/signup" : "/auth/login";
      const body = isSignup
        ? { email, password, full_name: fullName, org_name: orgName, country: "IN", currency: "INR" }
        : { email, password };
      const data = await apiFetch(path, { method: "POST", body: JSON.stringify(body) });
      setAuthSession(data.access_token, data);
      router.push("/");
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#0b1120] p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-[#0f172a] p-8 shadow-xl">
        <div className="flex items-center gap-2 mb-6">
          <ShieldCheck className="h-7 w-7 text-emerald-400" />
          <h1 className="text-xl font-bold">{isSignup ? "Create Business Account" : "Sign In to Auto Analyst"}</h1>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {isSignup && (
            <>
              <input className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
              <input className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Business / Shop / Company Name" value={orgName} onChange={(e) => setOrgName(e.target.value)} required />
            </>
          )}
          <input className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="email" placeholder="Work Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <input className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="password" placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />

          {error && <div className="text-xs text-rose-400">{error}</div>}

          <button type="submit" className="w-full rounded-lg bg-emerald-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400 transition">
            {isSignup ? "Start 14-Day Trial + $2 AI Credits" : "Sign In"}
          </button>
        </form>

        <button onClick={() => setIsSignup(!isSignup)} className="mt-4 w-full text-xs text-slate-400 hover:text-emerald-300">
          {isSignup ? "Already have an account? Sign in" : "New business? Create an account"}
        </button>
      </div>
    </div>
  );
}
