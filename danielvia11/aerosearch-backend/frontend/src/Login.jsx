import { useState } from "react"
import { supabase } from "./supabase"

export default function Login({ onLogin }) {
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState("")

  const iniciarSesion = async () => {
    if (!email || !password) return
    setCargando(true)
    setError("")

    const { data, error } = await supabase.auth.signInWithPassword({
      email,
      password
    })

    if (error) {
      setError("Correo o contraseña incorrectos.")
      setCargando(false)
      return
    }

    onLogin(data.user)
  }

  return (
    <div style={styles.page}>
      <div style={styles.card}>
        <h1 style={styles.logo}>
          <span style={styles.logoAzul}>Aero</span>Search
        </h1>
        <p style={styles.sub}>Torre de Control · Yopal, Casanare</p>

        <input
          style={styles.input}
          type="email"
          placeholder="Correo electrónico"
          value={email}
          onChange={e => setEmail(e.target.value)}
          onKeyDown={e => e.key === "Enter" && iniciarSesion()}
        />
        <input
          style={styles.input}
          type="password"
          placeholder="Contraseña"
          value={password}
          onChange={e => setPassword(e.target.value)}
          onKeyDown={e => e.key === "Enter" && iniciarSesion()}
        />

        {error && <p style={styles.error}>{error}</p>}

        <button style={styles.boton} onClick={iniciarSesion} disabled={cargando}>
          {cargando ? "Ingresando..." : "Ingresar"}
        </button>
      </div>
    </div>
  )
}

const styles = {
  page: { minHeight: "100vh", background: "#f5f7fa", display: "flex",
    alignItems: "center", justifyContent: "center" },
  card: { background: "#fff", borderRadius: 16, padding: "48px 40px",
    width: "100%", maxWidth: 400, boxShadow: "0 4px 24px rgba(0,0,0,0.08)",
    display: "flex", flexDirection: "column", gap: 16 },
  logo: { fontSize: 36, fontWeight: "bold", margin: 0, textAlign: "center" },
  logoAzul: { color: "#1a73e8" },
  sub: { color: "#888", fontSize: 13, textAlign: "center", margin: 0 },
  input: { padding: "12px 16px", borderRadius: 8, border: "1px solid #e0e0e0",
    fontSize: 15, outline: "none", color: "#222" },
  boton: { padding: "14px", background: "#1a73e8", color: "#fff",
    border: "none", borderRadius: 8, cursor: "pointer", fontSize: 15,
    fontWeight: "bold", marginTop: 8 },
  error: { color: "#d32f2f", fontSize: 13, margin: 0 }
}