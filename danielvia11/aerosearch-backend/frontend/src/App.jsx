import { useState, useEffect, useRef } from "react"
import { supabase } from "./supabase"
import Login from "./Login"
import Admin from "./Admin"
import Biblioteca from "./Biblioteca" // ← nuevo componente de biblioteca

export default function App() {
  const [usuario, setUsuario] = useState(null)
  const [perfil, setPerfil] = useState(null)
  const [vistaAdmin, setVistaAdmin] = useState(false)
  const [consulta, setConsulta] = useState("")
  const [resultado, setResultado] = useState(null)
  const [fuentes, setFuentes] = useState([])
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState("")
  const [buscado, setBuscado] = useState(false)
  const [abiertos, setAbiertos] = useState({})
  const [historial, setHistorial] = useState([])
  const [mostrarHistorial, setMostrarHistorial] = useState(false)
  const [vistaActual, setVistaActual] = useState("buscador") // ← "buscador" | "biblioteca"
  const historialRef = useRef(null)

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      setUsuario(session?.user ?? null)
    })
    supabase.auth.onAuthStateChange((_event, session) => {
      setUsuario(session?.user ?? null)
    })
  }, [])

  useEffect(() => {
    if (usuario) {
      cargarHistorial()
      supabase
        .from("perfiles")
        .select("rol")
        .eq("id", usuario.id)
        .single()
        .then(({ data }) => setPerfil(data))
    }
  }, [usuario])

  useEffect(() => {
    function handleClickOutside(e) {
      if (historialRef.current && !historialRef.current.contains(e.target)) {
        setMostrarHistorial(false)
      }
    }
    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  const cargarHistorial = async () => {
    const { data, error } = await supabase
      .from("consultas")
      .select("consulta, created_at")
      .eq("usuario_id", usuario.id)
      .order("created_at", { ascending: false })
      .limit(4)
    if (error) console.error("Error cargando historial:", error)
    if (data) setHistorial(data)
  }

  if (!usuario) return <Login onLogin={setUsuario} />
  if (vistaAdmin) return <Admin usuario={usuario} onVolver={() => setVistaAdmin(false)} />

  const toggleFuente = (i) => {
    setAbiertos(prev => ({ ...prev, [i]: !prev[i] }))
  }

  const cerrarSesion = async () => {
    await supabase.auth.signOut()
    setUsuario(null)
    setPerfil(null)
    setBuscado(false)
    setResultado(null)
    setFuentes([])
    setConsulta("")
  }

  // Vuelve al home del buscador limpiando resultados
  const volverAlHome = () => {
    setBuscado(false)
    setConsulta("")
    setResultado(null)
    setFuentes([])
    setVistaActual("buscador")
  }

  const buscar = async (consultaTexto = consulta) => {
    if (!consultaTexto.trim()) return
    setConsulta(consultaTexto)
    setCargando(true)
    setError("")
    setResultado(null)
    setFuentes([])
    setBuscado(true)
    setAbiertos({})
    setMostrarHistorial(false)
    setVistaActual("buscador") // al buscar siempre vuelve a la vista del buscador

    try {
      const apiUrl = import.meta.env.VITE_API_URL || "https://danielvia11-aerosearch-backend.hf.space"
      const res = await fetch(
        `${apiUrl}/buscar/?consulta=${encodeURIComponent(consultaTexto)}&n_resultados=8`
      )
      const data = await res.json()
      setResultado(data.resultado.respuesta)
      setFuentes(data.resultado.fuentes)

      const { error: errorSupabase } = await supabase.from("consultas").insert({
        usuario_id: usuario.id,
        consulta: consultaTexto,
        respuesta: data.resultado.respuesta,
        manuales_consultados: data.resultado.fuentes.map(f => f.fuente)
      })

      if (errorSupabase) console.error("Error guardando consulta:", errorSupabase)
      cargarHistorial()

    } catch (e) {
      setError("Error al conectar con el servidor.")
    } finally {
      setCargando(false)
    }
  }

  // ── Panel de historial (sin cambios) ─────────────────────────────────────
  const HistorialPanel = () => (
    <div ref={historialRef} style={styles.historialContainer}>
      <button
        style={styles.historialBtn}
        onClick={() => setMostrarHistorial(!mostrarHistorial)}
      >
        🕐 Historial
      </button>
      {mostrarHistorial && (
        <div style={styles.historialPanel}>
          <p style={styles.historialTitulo}>Últimas consultas</p>
          {historial.length === 0 ? (
            <p style={styles.historialVacio}>Sin consultas aún</p>
          ) : (
            historial.map((h, i) => (
              <div key={i} style={styles.historialItem} onClick={() => buscar(h.consulta)}>
                <span style={styles.historialTexto}>{h.consulta}</span>
                <span style={styles.historialFecha}>
                  {new Date(h.created_at).toLocaleDateString("es-CO", {
                    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"
                  })}
                </span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  )

  // ── Pestañas de navegación ────────────────────────────────────────────────
  // Se muestran en el header cuando ya se hizo alguna búsqueda,
  // o en la pantalla home como botones secundarios.
  const NavTabs = ({ compact = false }) => (
    <div style={compact ? styles.tabsCompact : styles.tabsHero}>
      <button
        style={{
          ...(compact ? styles.tabBtnCompact : styles.tabBtnHero),
          ...(vistaActual === "buscador"
            ? compact ? styles.tabActivoCompact : styles.tabActivoHero
            : {}),
        }}
        onClick={() => setVistaActual("buscador")}
      >
        🔍 Buscador
      </button>
      <button
        style={{
          ...(compact ? styles.tabBtnCompact : styles.tabBtnHero),
          ...(vistaActual === "biblioteca"
            ? compact ? styles.tabActivoCompact : styles.tabActivoHero
            : {}),
        }}
        onClick={() => setVistaActual("biblioteca")}
      >
        📚 Biblioteca
      </button>
    </div>
  )

  // ─────────────────────────────────────────────────────────────────────────
  // PANTALLA HOME (sin búsquedas aún)
  // ─────────────────────────────────────────────────────────────────────────
  if (!buscado) return (
    <div style={styles.page}>
      <div style={styles.hero}>
        {/* Barra de usuario */}
        <div style={styles.userBar}>
          <span style={styles.userEmail}>{usuario.email}</span>
          {perfil?.rol === "admin" && (
            <button style={styles.adminBtn} onClick={() => setVistaAdmin(true)}>
              ⚙️ Admin
            </button>
          )}
          <button style={styles.cerrarBtn} onClick={cerrarSesion}>Cerrar sesión</button>
        </div>

        {/* Logo */}
        <h1 style={styles.logo}>
          <span style={styles.logoAzul}>Aero</span>Search
        </h1>
        <p style={styles.logoSub}>Manuales Operativos · Torre de Control Yopal</p>

        {/* Pestañas en pantalla home */}
        <NavTabs compact={false} />

        {/* Contenido según pestaña activa */}
        {vistaActual === "buscador" ? (
          // Buscador centrado
          <div style={styles.searchBox}>
            <input
              style={styles.input}
              type="text"
              placeholder="Buscar procedimientos, definiciones, normativas..."
              value={consulta}
              onChange={e => setConsulta(e.target.value)}
              onKeyDown={e => e.key === "Enter" && buscar()}
              autoFocus
            />
            <button style={styles.boton} onClick={() => buscar()}>Buscar</button>
          </div>
        ) : (
          // Biblioteca en pantalla completa dentro del hero
          <div style={styles.bibliotecaHome}>
            <Biblioteca />
          </div>
        )}
      </div>
    </div>
  )

  // ─────────────────────────────────────────────────────────────────────────
  // PANTALLA CON HEADER COMPACTO (después de buscar)
  // ─────────────────────────────────────────────────────────────────────────
  return (
    <div style={styles.page}>
      <header style={styles.header}>
        {/* Logo — clic vuelve al home */}
        <h1 style={styles.logoSmall} onClick={volverAlHome}>
          <span style={styles.logoAzul}>Aero</span>Search
        </h1>

        {/* Barra de búsqueda compacta — solo visible en pestaña buscador */}
        {vistaActual === "buscador" && (
          <div style={styles.searchBoxSmall}>
            <input
              style={styles.inputSmall}
              type="text"
              value={consulta}
              onChange={e => setConsulta(e.target.value)}
              onKeyDown={e => e.key === "Enter" && buscar()}
            />
            <button style={styles.botonSmall} onClick={() => buscar()}>Buscar</button>
          </div>
        )}

        {/* Pestañas compactas en header */}
        <NavTabs compact={true} />

        {/* Controles de usuario */}
        <div style={styles.headerRight}>
          {vistaActual === "buscador" && <HistorialPanel />}
          {perfil?.rol === "admin" && (
            <button style={styles.adminBtn} onClick={() => setVistaAdmin(true)}>
              ⚙️ Admin
            </button>
          )}
          <button style={styles.cerrarBtnSmall} onClick={cerrarSesion}>
            Cerrar sesión
          </button>
        </div>
      </header>

      {/* Contenido principal según pestaña activa */}
      {vistaActual === "biblioteca" ? (
        // Vista biblioteca ocupa el ancho disponible
        <div style={styles.bibliotecaWrapper}>
          <Biblioteca />
        </div>
      ) : (
        // Vista buscador con resultados
        <main style={styles.main}>
          {cargando && (
            <div style={styles.cargandoBox}>
              <div style={styles.spinner}></div>
              <p style={styles.cargandoTexto}>Consultando manuales con IA...</p>
            </div>
          )}

          {error && <p style={styles.error}>{error}</p>}

          {resultado && (
            <div style={styles.respuestaBox}>
              <div style={styles.respuestaBadge}>Respuesta IA</div>
              <div style={styles.respuestaTexto} dangerouslySetInnerHTML={{
                __html: resultado
                  .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                  .replace(/\*(.*?)\*/g, '<em>$1</em>')
                  .replace(/^### (.*?)$/gm, '<h4 style="color:#1a73e8;margin:16px 0 8px 0">$1</h4>')
                  .replace(/^## (.*?)$/gm, '<h3 style="color:#1a73e8;margin:16px 0 8px 0">$1</h3>')
                  .replace(/^# (.*?)$/gm, '<h2 style="color:#1a73e8;margin:16px 0 8px 0">$1</h2>')
                  .replace(/^\d+\. (.*?)$/gm, '<div style="margin:6px 0;padding-left:16px">$&</div>')
                  .replace(/^- (.*?)$/gm, '<div style="margin:4px 0;padding-left:16px">• $1</div>')
                  .replace(/^\* (.*?)$/gm, '<div style="margin:4px 0;padding-left:16px">• $1</div>')
                  .replace(/\n\n/g, '<br/><br/>')
                  .replace(/\n/g, '<br/>')
              }} />
            </div>
          )}

          {fuentes.length > 0 && (
            <div style={styles.fuentesBox}>
              <p style={styles.fuentesTitulo}>Fragmentos consultados de los manuales</p>
              {fuentes.map((f, i) => (
                <div key={i} style={styles.fuenteItem}>
                  <button style={styles.fuenteBoton} onClick={() => toggleFuente(i)}>
                    <div style={styles.fuenteHeader}>
                      <span style={styles.fuenteNombre}>📄 {f.fuente}</span>
                      <div style={styles.fuenteHeaderRight}>
                        <span style={styles.fuentePagina}>Página {f.pagina}</span>
                        <span style={styles.chevron}>{abiertos[i] ? "▲" : "▼"}</span>
                      </div>
                    </div>
                  </button>
                  {abiertos[i] && (
                    <p style={styles.fuenteTexto}>
                      {f.texto.replace(/\\n/g, "\n")}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </main>
      )}
    </div>
  )
}

const styles = {
  page: { minHeight: "100vh", background: "#ffffff", fontFamily: "'Arial', sans-serif", color: "#222" },

  // ── Home / Hero ───────────────────────────────────────────────────────────
  hero: { display: "flex", flexDirection: "column", alignItems: "center",
    justifyContent: "flex-start", minHeight: "100vh", paddingTop: 120,
    paddingBottom: 80, position: "relative" },
  userBar: { position: "absolute", top: 20, right: 32, display: "flex", alignItems: "center", gap: 12 },
  userEmail: { color: "#888", fontSize: 13 },
  adminBtn: { background: "none", border: "none", color: "#1a73e8",
    fontSize: 12, cursor: "pointer", padding: "0", fontWeight: "normal" },
  cerrarBtn: { background: "none", border: "1px solid #e0e0e0", borderRadius: 20,
    padding: "6px 14px", cursor: "pointer", fontSize: 13, color: "#555" },
  logo: { fontSize: 52, fontWeight: "bold", letterSpacing: -2, margin: 0 },
  logoAzul: { color: "#1a73e8" },
  logoSub: { color: "#888", fontSize: 14, marginTop: 6, marginBottom: 24 },

  // Pestañas en home (debajo del logo)
  tabsHero: { display: "flex", gap: 8, marginBottom: 28 },
  tabBtnHero: { padding: "8px 22px", borderRadius: 24, border: "1.5px solid #dadce0",
    background: "#fff", color: "#5f6368", fontSize: 14, fontWeight: 500,
    cursor: "pointer", transition: "all 0.15s" },
  tabActivoHero: { background: "#1a73e8", color: "#fff", borderColor: "#1a73e8" },

  searchBox: { display: "flex", width: "100%", maxWidth: 580,
    boxShadow: "0 2px 12px rgba(0,0,0,0.12)", borderRadius: 30, overflow: "hidden",
    border: "1px solid #e0e0e0" },
  input: { flex: 1, padding: "16px 24px", fontSize: 16, border: "none",
    outline: "none", background: "#fff", color: "#222" },
  boton: { padding: "16px 28px", background: "#1a73e8", color: "#fff",
    border: "none", cursor: "pointer", fontSize: 15, fontWeight: "bold" },

  // Biblioteca dentro del hero (ancho completo con margen)
  bibliotecaHome: { width: "100%", maxWidth: 1100, padding: "0 20px", marginTop: 8 },

  // ── Header compacto ───────────────────────────────────────────────────────
  header: { display: "flex", alignItems: "center", gap: 16, padding: "12px 24px",
    borderBottom: "1px solid #e0e0e0", position: "sticky", top: 0,
    background: "#fff", zIndex: 10, flexWrap: "wrap" },
  logoSmall: { fontSize: 24, fontWeight: "bold", margin: 0, cursor: "pointer",
    whiteSpace: "nowrap", flexShrink: 0 },
  searchBoxSmall: { display: "flex", flex: 1, maxWidth: 520,
    border: "1px solid #e0e0e0", borderRadius: 30, overflow: "hidden",
    boxShadow: "0 1px 6px rgba(0,0,0,0.08)" },
  inputSmall: { flex: 1, padding: "10px 20px", fontSize: 15, border: "none",
    outline: "none", background: "#fff", color: "#222" },
  botonSmall: { padding: "10px 20px", background: "#1a73e8", color: "#fff",
    border: "none", cursor: "pointer", fontSize: 14, fontWeight: "bold" },

  // Pestañas en header compacto
  tabsCompact: { display: "flex", gap: 4, flexShrink: 0 },
  tabBtnCompact: { padding: "6px 14px", borderRadius: 20, border: "1.5px solid #dadce0",
    background: "#fff", color: "#5f6368", fontSize: 13, fontWeight: 500,
    cursor: "pointer", transition: "all 0.15s", whiteSpace: "nowrap" },
  tabActivoCompact: { background: "#1a73e8", color: "#fff", borderColor: "#1a73e8" },

  headerRight: { display: "flex", alignItems: "center", gap: 10, marginLeft: "auto" },
  cerrarBtnSmall: { background: "none", border: "1px solid #e0e0e0", borderRadius: 20,
    padding: "6px 14px", cursor: "pointer", fontSize: 13, color: "#555", whiteSpace: "nowrap" },

  // Wrapper de biblioteca en vista con header
  bibliotecaWrapper: { maxWidth: 1100, margin: "0 auto", padding: "0 20px" },

  // ── Historial ─────────────────────────────────────────────────────────────
  historialContainer: { position: "relative" },
  historialBtn: { background: "none", border: "1px solid #e0e0e0", borderRadius: 20,
    padding: "6px 14px", cursor: "pointer", fontSize: 13, color: "#555",
    whiteSpace: "nowrap", display: "flex", alignItems: "center", gap: 6 },
  historialPanel: { position: "absolute", top: "calc(100% + 10px)", right: 0,
    background: "#fff", border: "1px solid #e0e0e0", borderRadius: 12,
    boxShadow: "0 4px 20px rgba(0,0,0,0.1)", width: 320, zIndex: 100, overflow: "hidden" },
  historialTitulo: { color: "#888", fontSize: 11, textTransform: "uppercase",
    letterSpacing: 0.5, padding: "12px 16px 8px", margin: 0,
    borderBottom: "1px solid #f0f0f0" },
  historialVacio: { color: "#aaa", fontSize: 13, padding: "16px", textAlign: "center" },
  historialItem: { padding: "12px 16px", cursor: "pointer", borderBottom: "1px solid #f5f5f5",
    display: "flex", flexDirection: "column", gap: 4 },
  historialTexto: { color: "#222", fontSize: 14, lineHeight: 1.4 },
  historialFecha: { color: "#aaa", fontSize: 11 },

  // ── Resultados de búsqueda ────────────────────────────────────────────────
  main: { maxWidth: 760, margin: "32px auto", padding: "0 24px" },
  cargandoBox: { display: "flex", alignItems: "center", gap: 12, marginBottom: 24 },
  spinner: { width: 20, height: 20, border: "3px solid #e0e0e0",
    borderTop: "3px solid #1a73e8", borderRadius: "50%",
    animation: "spin 0.8s linear infinite" },
  cargandoTexto: { color: "#888", fontSize: 14 },
  error: { color: "#d32f2f", fontSize: 14 },
  respuestaBox: { background: "#f0f7ff", border: "1px solid #c5deff",
    borderRadius: 12, padding: "20px 24px", marginBottom: 28 },
  respuestaBadge: { display: "inline-block", background: "#1a73e8", color: "#fff",
    fontSize: 11, fontWeight: "bold", padding: "3px 10px", borderRadius: 20,
    marginBottom: 12, letterSpacing: 0.5 },
  respuestaTexto: { color: "#222", fontSize: 15, lineHeight: 1.8, margin: 0 },
  fuentesBox: { marginTop: 8 },
  fuentesTitulo: { color: "#888", fontSize: 12, marginBottom: 12,
    textTransform: "uppercase", letterSpacing: 0.5 },
  fuenteItem: { border: "1px solid #e8e8e8", borderRadius: 10,
    marginBottom: 10, background: "#fafafa", overflow: "hidden" },
  fuenteBoton: { width: "100%", background: "none", border: "none",
    cursor: "pointer", padding: "14px 20px", textAlign: "left" },
  fuenteHeader: { display: "flex", justifyContent: "space-between", alignItems: "center" },
  fuenteHeaderRight: { display: "flex", alignItems: "center", gap: 12 },
  fuenteNombre: { color: "#1a73e8", fontSize: 13, fontWeight: "bold" },
  fuentePagina: { color: "#888", fontSize: 12 },
  chevron: { color: "#1a73e8", fontSize: 12 },
  fuenteTexto: { color: "#555", fontSize: 13, lineHeight: 1.7,
    whiteSpace: "pre-wrap", margin: 0, padding: "0 20px 16px 20px",
    borderTop: "1px solid #e8e8e8" },
}
