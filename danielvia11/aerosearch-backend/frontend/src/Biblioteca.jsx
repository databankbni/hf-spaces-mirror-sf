// Biblioteca.jsx
// Sección de biblioteca visual de manuales operativos para AeroSearch.
// Muestra las carátulas de los manuales con filtros por categoría y búsqueda de texto.
// Al hacer clic en una tarjeta, muestra un modal con información y opciones de acceso.
//
// El catálogo ya NO está hardcodeado -- se obtiene en vivo de GET /manuales/
// del backend, que lista los PDFs reales de data/manuales/ (158 archivos a
// la fecha) con nombre legible y categoría ya resueltos por el mismo
// backend (nombre_legible() de embeddings.py). Esto evita que la
// biblioteca se desincronice del corpus real, como pasaba con la lista
// fija de 18 manuales "representativos" que tenía antes.

import { useState, useMemo, useEffect } from "react";

const API_URL = import.meta.env.VITE_API_URL || "https://danielvia11-aerosearch-backend.hf.space";

// ─────────────────────────────────────────────
// PALETA Y ESTILOS por categoría
// (deben coincidir con las categorías que devuelve _categoria_manual()
// en app/routers/manuales.py del backend)
// ─────────────────────────────────────────────
const CATEGORIA_META = {
  "OACI / Internacional": {
    color: "#1a73e8",      // azul AeroSearch
    bgLight: "#e8f0fe",
    icono: "🌐",
    abrev: "OACI",
  },
  "AIP Colombia": {
    color: "#0b7a3e",      // verde institucional
    bgLight: "#e6f4ed",
    icono: "🗺️",
    abrev: "AIP",
  },
  "Normativa Nacional": {
    color: "#c0392b",      // rojo normativo
    bgLight: "#fdecea",
    icono: "📋",
    abrev: "RAC",
  },
  "Circulares Aeronáutica Civil": {
    color: "#b8860b",      // ambar
    bgLight: "#fdf3e0",
    icono: "📰",
    abrev: "AIC",
  },
  "Otros": {
    color: "#5f6368",      // gris neutro
    bgLight: "#eef0f2",
    icono: "📁",
    abrev: "OTR",
  },
};

const CATEGORIAS = ["Todas", ...Object.keys(CATEGORIA_META)];

// ─────────────────────────────────────────────
// COMPONENTE PRINCIPAL
// ─────────────────────────────────────────────
export default function Biblioteca() {
  const [manuales, setManuales] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [categoriaActiva, setCategoriaActiva] = useState("Todas");
  const [busqueda, setBusqueda] = useState("");
  const [manualSeleccionado, setManualSeleccionado] = useState(null); // controla el modal

  // El catálogo se obtiene en vivo del backend (ver nota al inicio del
  // archivo) -- no depende de una lista hardcodeada que se desincroniza
  // del corpus real.
  useEffect(() => {
    fetch(`${API_URL}/manuales/`)
      .then((res) => {
        if (!res.ok) throw new Error(`El servidor respondió ${res.status}`);
        return res.json();
      })
      .then((datos) => setManuales(datos))
      .catch((err) => setError(err.message))
      .finally(() => setCargando(false));
  }, []);

  // Filtra manuales según categoría activa y texto de búsqueda
  const manualesFiltrados = useMemo(() => {
    return manuales.filter((m) => {
      const coincideCategoria =
        categoriaActiva === "Todas" || m.categoria === categoriaActiva;
      const coincideBusqueda =
        busqueda.trim() === "" ||
        m.nombre.toLowerCase().includes(busqueda.toLowerCase()) ||
        m.archivo.toLowerCase().includes(busqueda.toLowerCase());
      return coincideCategoria && coincideBusqueda;
    });
  }, [manuales, categoriaActiva, busqueda]);

  return (
    <div style={estilos.contenedor}>
      {/* ── Encabezado de sección ── */}
      <div style={estilos.encabezado}>
        <h2 style={estilos.titulo}>Biblioteca de Manuales</h2>
        <p style={estilos.subtitulo}>
          {cargando
            ? "Cargando catálogo..."
            : error
            ? "No se pudo cargar el catálogo"
            : `${manuales.length} documentos operativos indexados`}
        </p>
      </div>

      {error && (
        <div style={estilos.sinResultados}>
          <span style={{ fontSize: 40 }}>⚠️</span>
          <p>No se pudo conectar con el servidor para cargar la biblioteca. Intenta de nuevo más tarde.</p>
        </div>
      )}

      {cargando && (
        <div style={estilos.sinResultados}>
          <span style={{ fontSize: 40 }}>⏳</span>
          <p>Cargando catálogo de manuales…</p>
        </div>
      )}

      {!cargando && !error && (
      <>
      {/* ── Barra de controles: búsqueda + filtros ── */}
      <div style={estilos.controles}>
        {/* Buscador de texto */}
        <div style={estilos.buscadorWrapper}>
          <span style={estilos.iconoBusqueda}>🔍</span>
          <input
            type="text"
            placeholder="Buscar manual..."
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            style={estilos.inputBusqueda}
          />
          {/* Botón para limpiar búsqueda */}
          {busqueda && (
            <button
              onClick={() => setBusqueda("")}
              style={estilos.btnLimpiar}
              title="Limpiar búsqueda"
            >
              ✕
            </button>
          )}
        </div>

        {/* Filtros por categoría */}
        <div style={estilos.filtros}>
          {CATEGORIAS.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategoriaActiva(cat)}
              style={{
                ...estilos.btnFiltro,
                // Resalta el filtro activo con el color de su categoría
                ...(categoriaActiva === cat
                  ? {
                      backgroundColor:
                        cat === "Todas"
                          ? "#1a73e8"
                          : CATEGORIA_META[cat]?.color,
                      color: "#fff",
                      borderColor:
                        cat === "Todas"
                          ? "#1a73e8"
                          : CATEGORIA_META[cat]?.color,
                    }
                  : {}),
              }}
            >
              {cat !== "Todas" && (
                <span style={{ marginRight: 4 }}>
                  {CATEGORIA_META[cat]?.icono}
                </span>
              )}
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* ── Contador de resultados ── */}
      <p style={estilos.contador}>
        {manualesFiltrados.length === 0
          ? "Sin resultados"
          : `${manualesFiltrados.length} manual${manualesFiltrados.length !== 1 ? "es" : ""}`}
      </p>

      {/* ── Galería de tarjetas ── */}
      {manualesFiltrados.length > 0 ? (
        <div style={estilos.galeria}>
          {manualesFiltrados.map((manual) => (
            <TarjetaManual
              key={manual.archivo}
              manual={manual}
              meta={CATEGORIA_META[manual.categoria]}
              onClick={() => setManualSeleccionado(manual)}
            />
          ))}
        </div>
      ) : (
        <div style={estilos.sinResultados}>
          <span style={{ fontSize: 40 }}>📭</span>
          <p>No se encontraron manuales con ese criterio.</p>
        </div>
      )}
      </>
      )}

      {/* ── Modal de detalle ── */}
      {manualSeleccionado && (
        <Modal
          manual={manualSeleccionado}
          meta={CATEGORIA_META[manualSeleccionado.categoria]}
          onCerrar={() => setManualSeleccionado(null)}
        />
      )}
    </div>
  );
}

// ─────────────────────────────────────────────
// COMPONENTE: Tarjeta de manual
// ─────────────────────────────────────────────
function TarjetaManual({ manual, meta, onClick }) {
  const [hovered, setHovered] = useState(false);

  return (
    <div
      onClick={onClick}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      style={{
        ...estilos.tarjeta,
        boxShadow: hovered
          ? "0 8px 24px rgba(26,115,232,0.18)"
          : "0 2px 8px rgba(0,0,0,0.08)",
        transform: hovered ? "translateY(-3px)" : "translateY(0)",
        cursor: "pointer",
      }}
    >
      {/* Banda superior con color de categoría — simula "carátula" */}
      <div
        style={{
          ...estilos.caratula,
          background: `linear-gradient(135deg, ${meta.color} 60%, ${meta.bgLight} 100%)`,
        }}
      >
        <span style={estilos.iconoCaratula}>{meta.icono}</span>
        {/* Etiqueta de abreviatura flotante */}
        <span
          style={{
            ...estilos.badge,
            backgroundColor: "rgba(255,255,255,0.22)",
            color: "#fff",
          }}
        >
          {meta.abrev}
        </span>
      </div>

      {/* Cuerpo de la tarjeta */}
      <div style={estilos.tarjetaCuerpo}>
        <p style={estilos.tarjetaNombre}>{manual.nombre}</p>
        <p style={estilos.tarjetaEdicion}>{manual.archivo}</p>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
// COMPONENTE: Modal de detalle del manual
// ─────────────────────────────────────────────
function Modal({ manual, meta, onCerrar }) {
  // Cierra el modal al hacer clic en el fondo oscuro
  const handleFondoClick = (e) => {
    if (e.target === e.currentTarget) onCerrar();
  };

  return (
    <div style={estilos.modalFondo} onClick={handleFondoClick}>
      <div style={estilos.modalCaja}>
        {/* Encabezado del modal con color de categoría */}
        <div
          style={{
            ...estilos.modalHeader,
            background: `linear-gradient(135deg, ${meta.color}, ${meta.bgLight})`,
          }}
        >
          <span style={{ fontSize: 36 }}>{meta.icono}</span>
          <button onClick={onCerrar} style={estilos.btnCerrar} title="Cerrar">
            ✕
          </button>
        </div>

        {/* Contenido del modal */}
        <div style={estilos.modalContenido}>
          {/* Badge de categoría */}
          <span
            style={{
              ...estilos.badge,
              backgroundColor: meta.bgLight,
              color: meta.color,
              fontSize: 12,
              marginBottom: 10,
              display: "inline-block",
            }}
          >
            {manual.categoria}
          </span>

          <h3 style={estilos.modalNombre}>{manual.nombre}</h3>

          {/* Nombre real del archivo (informativo) */}
          <div style={estilos.rutaBox}>
            <span style={estilos.rutaLabel}>Archivo:</span>
            <code style={estilos.rutaTexto}>{manual.archivo}</code>
          </div>

          {/* Botones de acción -- apuntan al backend, que sirve el PDF real */}
          <div style={estilos.modalBotones}>
            <a
              href={`${API_URL}/manuales/${encodeURIComponent(manual.archivo)}`}
              target="_blank"
              rel="noopener noreferrer"
              style={{ ...estilos.btnAccion, backgroundColor: meta.color }}
            >
              📄 Abrir manual
            </a>
            <a
              href={`${API_URL}/manuales/${encodeURIComponent(manual.archivo)}`}
              download
              style={{
                ...estilos.btnAccion,
                backgroundColor: "#fff",
                color: meta.color,
                border: `1.5px solid ${meta.color}`,
              }}
            >
              ⬇️ Descargar
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
// ESTILOS (inline — compatibles con cualquier proyecto React)
// ─────────────────────────────────────────────
const estilos = {
  // Layout general
  contenedor: {
    fontFamily: "'Google Sans', 'Segoe UI', sans-serif",
    maxWidth: 1100,
    margin: "0 auto",
    padding: "32px 20px",
    color: "#202124",
  },

  // Encabezado
  encabezado: {
    marginBottom: 28,
  },
  titulo: {
    fontSize: 26,
    fontWeight: 600,
    color: "#202124",
    margin: 0,
  },
  subtitulo: {
    fontSize: 14,
    color: "#5f6368",
    marginTop: 4,
  },

  // Controles
  controles: {
    display: "flex",
    flexDirection: "column",
    gap: 14,
    marginBottom: 16,
  },

  // Buscador
  buscadorWrapper: {
    display: "flex",
    alignItems: "center",
    border: "1.5px solid #dadce0",
    borderRadius: 24,
    padding: "8px 16px",
    backgroundColor: "#fff",
    maxWidth: 480,
    gap: 8,
  },
  iconoBusqueda: {
    fontSize: 16,
    color: "#5f6368",
    flexShrink: 0,
  },
  inputBusqueda: {
    border: "none",
    outline: "none",
    fontSize: 15,
    flex: 1,
    color: "#202124",
    backgroundColor: "transparent",
  },
  btnLimpiar: {
    background: "none",
    border: "none",
    cursor: "pointer",
    color: "#5f6368",
    fontSize: 14,
    padding: "0 2px",
  },

  // Filtros de categoría
  filtros: {
    display: "flex",
    flexWrap: "wrap",
    gap: 8,
  },
  btnFiltro: {
    padding: "6px 16px",
    borderRadius: 20,
    border: "1.5px solid #dadce0",
    backgroundColor: "#fff",
    color: "#3c4043",
    fontSize: 13,
    fontWeight: 500,
    cursor: "pointer",
    transition: "all 0.18s ease",
    display: "flex",
    alignItems: "center",
  },

  // Contador
  contador: {
    fontSize: 13,
    color: "#5f6368",
    marginBottom: 20,
  },

  // Galería
  galeria: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fill, minmax(190px, 1fr))",
    gap: 20,
  },

  // Tarjeta
  tarjeta: {
    borderRadius: 12,
    overflow: "hidden",
    backgroundColor: "#fff",
    border: "1px solid #e8eaed",
    transition: "box-shadow 0.2s ease, transform 0.2s ease",
  },
  caratula: {
    height: 110,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    position: "relative",
  },
  iconoCaratula: {
    fontSize: 38,
    filter: "drop-shadow(0 2px 4px rgba(0,0,0,0.15))",
  },
  badge: {
    position: "absolute",
    top: 8,
    right: 8,
    padding: "2px 8px",
    borderRadius: 10,
    fontSize: 11,
    fontWeight: 600,
    letterSpacing: 0.5,
  },
  tarjetaCuerpo: {
    padding: "12px 14px 14px",
  },
  tarjetaNombre: {
    fontSize: 13,
    fontWeight: 600,
    color: "#202124",
    margin: 0,
    lineHeight: 1.4,
    display: "-webkit-box",
    WebkitLineClamp: 3,
    WebkitBoxOrient: "vertical",
    overflow: "hidden",
  },
  tarjetaEdicion: {
    fontSize: 11,
    color: "#5f6368",
    marginTop: 4,
    marginBottom: 0,
  },

  // Sin resultados
  sinResultados: {
    textAlign: "center",
    padding: "60px 20px",
    color: "#5f6368",
    fontSize: 15,
  },

  // Modal — fondo oscuro
  modalFondo: {
    position: "fixed",
    inset: 0,
    backgroundColor: "rgba(0,0,0,0.45)",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    zIndex: 1000,
    padding: 20,
  },
  modalCaja: {
    backgroundColor: "#fff",
    borderRadius: 16,
    width: "100%",
    maxWidth: 440,
    overflow: "hidden",
    boxShadow: "0 24px 60px rgba(0,0,0,0.25)",
  },
  modalHeader: {
    height: 90,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    position: "relative",
  },
  btnCerrar: {
    position: "absolute",
    top: 12,
    right: 14,
    background: "rgba(255,255,255,0.25)",
    border: "none",
    borderRadius: "50%",
    width: 28,
    height: 28,
    cursor: "pointer",
    fontSize: 14,
    color: "#fff",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
  },
  modalContenido: {
    padding: "20px 24px 28px",
  },
  modalNombre: {
    fontSize: 17,
    fontWeight: 700,
    color: "#202124",
    margin: "0 0 4px",
    lineHeight: 1.35,
  },
  modalEdicion: {
    fontSize: 13,
    color: "#5f6368",
    margin: "0 0 12px",
  },
  modalDescripcion: {
    fontSize: 14,
    color: "#3c4043",
    lineHeight: 1.6,
    marginBottom: 16,
  },
  rutaBox: {
    backgroundColor: "#f8f9fa",
    border: "1px solid #e8eaed",
    borderRadius: 8,
    padding: "8px 12px",
    marginBottom: 20,
    display: "flex",
    gap: 8,
    alignItems: "flex-start",
    flexWrap: "wrap",
  },
  rutaLabel: {
    fontSize: 12,
    fontWeight: 600,
    color: "#5f6368",
    flexShrink: 0,
    marginTop: 1,
  },
  rutaTexto: {
    fontSize: 11,
    color: "#3c4043",
    wordBreak: "break-all",
    fontFamily: "monospace",
  },
  modalBotones: {
    display: "flex",
    gap: 10,
    marginBottom: 14,
  },
  btnAccion: {
    flex: 1,
    padding: "10px 0",
    borderRadius: 8,
    border: "none",
    fontSize: 13,
    fontWeight: 600,
    cursor: "pointer",
    textDecoration: "none",
    textAlign: "center",
    color: "#fff",
    display: "block",
    transition: "opacity 0.15s",
  },
  notaLocal: {
    fontSize: 11,
    color: "#80868b",
    margin: 0,
    lineHeight: 1.5,
  },
};
