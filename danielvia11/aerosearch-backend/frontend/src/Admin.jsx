import { useState, useEffect } from "react"
import { supabase } from "./supabase"

export default function Admin({ usuario, onVolver }) {
  const [consultas, setConsultas] = useState([])
  const [usuarios, setUsuarios] = useState([])
  const [cargando, setCargando] = useState(true)
  const [vista, setVista] = useState("consultas")

  useEffect(() => {
    cargarDatos()
  }, [])

  const cargarDatos = async () => {
    setCargando(true)

    const { data: consultasData } = await supabase
      .from("consultas")
      .select("consulta, respuesta, created_at, usuario_id, manuales_consultados")
      .order("created_at", { ascending: false })
      .limit(50)

    const { data: perfilesData } = await supabase
      .from("perfiles")
      .select("id, email, rol, created_at")

    if (consultasData) setConsultas(consultasData)
    if (perfilesData) setUsuarios(perfilesData)
    setCargando(false)
  }

  const emailDeUsuario = (id) => {
    const perfil = usuarios.find(u => u.id === id)
    return perfil ? perfil.email : "Usuario desconocido"
  }

  return (
    <div style={styles.page}>
      <header style={styles.header}>
        <h1 style={styles.logo}>
          <span style={styles.logoAzul}>Aero</span>Search
          <span style={styles.adminBadge}>Admin</span>
        </h1>
        <div style={styles.headerRight}>
          <button style={styles.btnVolver} onClick={onVolver}>← Ir al buscador</button>
          <span style={styles.userEmail}>{usuario.email}</span>
        </div>
      </header>

      <main style={styles.main}>
        <h2 style={styles.titulo}>Panel de Administrador</h2>

        {/* Tabs */}
        <div style={styles.tabs}>
          <button
            style={{ ...styles.tab, ...(vista === "consultas" ? styles.tabActivo : {}) }}
            onClick={() => setVista("consultas")}
          >
            📋 Historial global ({consultas.length})
          </button>
          <button
            style={{ ...styles.tab, ...(vista === "usuarios" ? styles.tabActivo : {}) }}
            onClick={() => setVista("usuarios")}
          >
            👥 Usuarios ({usuarios.length})
          </button>
        </div>

        {cargando && <p style={styles.cargando}>Cargando datos...</p>}

        {/* Vista historial */}
        {!cargando && vista === "consultas" && (
          <div>
            {consultas.length === 0 ? (
              <p style={styles.vacio}>No hay consultas registradas aún.</p>
            ) : (
              consultas.map((c, i) => (
                <div key={i} style={styles.card}>
                  <div style={styles.cardHeader}>
                    <span style={styles.cardUsuario}>👤 {emailDeUsuario(c.usuario_id)}</span>
                    <span style={styles.cardFecha}>
                      {new Date(c.created_at).toLocaleDateString("es-CO", {
                        day: "2-digit", month: "short", year: "numeric",
                        hour: "2-digit", minute: "2-digit"
                      })}
                    </span>
                  </div>
                  <p style={styles.cardConsulta}>🔍 {c.consulta}</p>
                  {c.manuales_consultados && (
                    <p style={styles.cardManuales}>
                      📄 {c.manuales_consultados.join(", ")}
                    </p>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {/* Vista usuarios */}
        {!cargando && vista === "usuarios" && (
          <div>
            {usuarios.map((u, i) => (
              <div key={i} style={styles.card}>
                <div style={styles.cardHeader}>
                  <span style={styles.cardUsuario}>👤 {u.email}</span>
                  <span style={{ ...styles.rolBadge, background: u.rol === "admin" ? "#1a73e8" : "#888" }}>
                    {u.rol}
                  </span>
                </div>
                <p style={styles.cardFecha}>
                  Registrado: {new Date(u.created_at).toLocaleDateString("es-CO")}
                </p>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  )
}

const styles = {
  page: { minHeight: "100vh", background: "#f5f7fa", fontFamily: "Arial, sans-serif" },
  header: { background: "#fff", borderBottom: "1px solid #e0e0e0", padding: "14px 32px",
    display: "flex", alignItems: "center", justifyContent: "space-between",
    position: "sticky", top: 0, zIndex: 10 },
  logo: { fontSize: 26, fontWeight: "bold", margin: 0, display: "flex", alignItems: "center", gap: 10 },
  logoAzul: { color: "#1a73e8" },
  adminBadge: { background: "#1a73e8", color: "#fff", fontSize: 11, fontWeight: "bold",
    padding: "3px 10px", borderRadius: 20, letterSpacing: 0.5 },
  headerRight: { display: "flex", alignItems: "center", gap: 16 },
  btnVolver: { background: "none", border: "1px solid #e0e0e0", borderRadius: 20,
    padding: "8px 16px", cursor: "pointer", fontSize: 13, color: "#1a73e8" },
  userEmail: { color: "#888", fontSize: 13 },
  main: { maxWidth: 900, margin: "32px auto", padding: "0 24px" },
  titulo: { color: "#1F3864", fontSize: 22, marginBottom: 24 },
  tabs: { display: "flex", gap: 8, marginBottom: 24 },
  tab: { padding: "10px 20px", borderRadius: 8, border: "1px solid #e0e0e0",
    background: "#fff", cursor: "pointer", fontSize: 14, color: "#555" },
  tabActivo: { background: "#1a73e8", color: "#fff", border: "1px solid #1a73e8" },
  cargando: { color: "#888", textAlign: "center", marginTop: 40 },
  vacio: { color: "#aaa", textAlign: "center", marginTop: 40 },
  card: { background: "#fff", border: "1px solid #e8e8e8", borderRadius: 10,
    padding: "16px 20px", marginBottom: 12 },
  cardHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 },
  cardUsuario: { color: "#1a73e8", fontSize: 13, fontWeight: "bold" },
  cardFecha: { color: "#aaa", fontSize: 12 },
  cardConsulta: { color: "#222", fontSize: 14, margin: "4px 0" },
  cardManuales: { color: "#888", fontSize: 12, margin: "4px 0" },
  rolBadge: { color: "#fff", fontSize: 11, fontWeight: "bold",
    padding: "3px 10px", borderRadius: 20 },
}