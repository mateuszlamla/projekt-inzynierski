import { rowsLabel } from "../../utils/rowsLabel";
import { NavLink } from "react-router-dom";
import { useDatasetStore } from "../../store/useDatasetStore";
import { BrandLogo, BrandName } from "../brand/BrandMark";
import { useThemeStore } from "../../store/useThemeStore";

function ThemeToggle() {
  const { theme, toggleTheme } = useThemeStore();
  const label = theme === "dark" ? "Włącz jasny motyw" : "Włącz ciemny motyw";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      title={label}
      aria-label={label}
      className="p-1.5 rounded-lg text-slate-400 hover:text-slate-200 bg-slate-900 hover:bg-slate-800 border border-slate-800 transition-colors cursor-pointer"
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        {theme === "dark" ? (
          <>
            <circle cx="12" cy="12" r="4"></circle>
            <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"></path>
          </>
        ) : (
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"></path>
        )}
      </svg>
    </button>
  );
}

function ContrastToggle() {
  const { highContrast, toggleContrast } = useThemeStore();

  return (
    <button
      type="button"
      onClick={toggleContrast}
      title={highContrast ? "Wyłącz wysoki kontrast" : "Włącz wysoki kontrast"}
      aria-label="Wysoki kontrast"
      aria-pressed={highContrast}
      className={`p-1.5 rounded-lg border transition-colors cursor-pointer ${
        highContrast
          ? "bg-paper text-slate-950 border-paper"
          : "text-slate-400 hover:text-slate-200 bg-slate-900 hover:bg-slate-800 border-slate-800"
      }`}
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="9"></circle>
        <path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"></path>
      </svg>
    </button>
  );
}

export function Navbar() {
  const { fileName, rowsCount } = useDatasetStore();
  const navItems = [
    {
      to: "/",
      label: "Potok Danych",
      sublabel: "Węzły & Canvas",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <ellipse cx="12" cy="5" rx="9" ry="3"></ellipse>
          <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path>
          <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path>
        </svg>
      ),
    },
    {
      to: "/charts/new",
      label: "Kreator Wykresów",
      sublabel: "Drag & Drop",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <line x1="18" y1="20" x2="18" y2="10"></line>
          <line x1="12" y1="20" x2="12" y2="4"></line>
          <line x1="6" y1="20" x2="6" y2="14"></line>
        </svg>
      ),
    },
    {
      to: "/dashboards",
      label: "Dashboardy",
      sublabel: "Siatka Kafelków",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <rect x="3" y="3" width="7" height="7"></rect>
          <rect x="14" y="3" width="7" height="7"></rect>
          <rect x="14" y="14" width="7" height="7"></rect>
          <rect x="3" y="14" width="7" height="7"></rect>
        </svg>
      ),
    },
    {
      to: "/script-editor",
      label: "Edytor Skryptów",
      sublabel: "Docker Sandbox",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <polyline points="16 18 22 12 16 6"></polyline>
          <polyline points="8 6 2 12 8 18"></polyline>
        </svg>
      ),
    },
  ];

  return (
    <header className="h-14 bg-slate-950 text-slate-100 border-b border-slate-800 flex items-center justify-between px-5 shrink-0 z-30 select-none shadow-md">
      {/* Brand / Logo */}
      <div className="flex items-center gap-3">
        <BrandLogo />
        <div>
          <BrandName />
          <div className="text-[10px] text-slate-400 leading-none">Platforma Wizualizacji & Analizy</div>
        </div>
      </div>

      {/* Nawigacja główna */}
      <nav className="flex items-center gap-1 bg-slate-900/90 p-1 rounded-xl border border-slate-800/80">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            className={({ isActive }) =>
              `flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                isActive
                  ? "bg-gradient-to-r from-brand-accent to-brand text-on-brand shadow-sm shadow-brand-500/20 font-semibold"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
              }`
            }
          >
            {item.icon}
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      {/* Status i środowisko */}
      <div className="flex items-center gap-3">
        {fileName && (
          <div className="flex items-center gap-2 text-xs bg-brand-950/70 border border-brand-800 text-brand-200 px-3 py-1 rounded-lg shadow-xs">
            <span className="w-2 h-2 rounded-full bg-brand-400"></span>
            <span className="font-semibold truncate max-w-[150px]">{fileName}</span>
            <span className="text-[10px] text-brand-300 font-mono">({rowsLabel(rowsCount)})</span>
          </div>
        )}

        <div className="flex items-center gap-1.5 text-[11px] text-slate-400 bg-slate-900 px-2.5 py-1 rounded-md border border-slate-800">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
          <span>FastAPI :8000</span>
        </div>

        <NavLink
          to="/brand"
          title="Panel marki"
          aria-label="Panel marki"
          className={({ isActive }) =>
            `p-1.5 rounded-lg border transition-colors ${
              isActive
                ? "bg-brand text-on-brand border-brand"
                : "text-slate-400 hover:text-slate-200 bg-slate-900 hover:bg-slate-800 border-slate-800"
            }`
          }
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 2a10 10 0 1 0 0 20c1.4 0 2-.9 2-1.8 0-1.2-1-1.6-1-2.7 0-.9.7-1.5 1.6-1.5H17a5 5 0 0 0 5-5c0-5-4.5-9-10-9z"></path>
            <path d="M7.5 12h.01M9.5 7.5h.01M14.5 7.5h.01M17 11h.01"></path>
          </svg>
        </NavLink>
        <ContrastToggle />
        <ThemeToggle />
      </div>
    </header>
  );
}
