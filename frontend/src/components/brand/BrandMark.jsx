import { selectVisibleBrand, useBrandStore } from "../../store/useBrandStore";
import { brandInitials } from "../../utils/brandColors";

/** Logo klienta albo kafelek z inicjałami. */
export function BrandLogo() {
  const { name, logo_url: logoUrl } = useBrandStore(selectVisibleBrand);

  if (logoUrl) {
    return (
      // Białe tło: logo z przezroczystym tłem i ciemnym napisem zniknęłoby na ciemnym pasku
      <img
        src={logoUrl}
        alt={name || "Logo"}
        className="h-9 max-w-[140px] object-contain rounded-lg bg-paper p-1"
      />
    );
  }
  return (
    <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-brand-accent to-brand flex items-center justify-center font-black text-on-brand text-sm shadow-md shadow-brand-500/20 shrink-0">
      {brandInitials(name) || "DF"}
    </div>
  );
}

export function BrandName() {
  const { name, logo_url: logoUrl } = useBrandStore(selectVisibleBrand);

  if (name) {
    return (
      <div className="font-extrabold text-sm tracking-tight text-white truncate max-w-[180px]" title={name}>
        {name}
      </div>
    );
  }
  // Samo logo zwykle zawiera nazwę firmy
  if (logoUrl) return null;
  return (
    <span className="font-extrabold text-sm tracking-tight text-white flex items-center gap-1.5">
      DataFlow <span className="text-brand-400 font-medium text-xs">Builder</span>
    </span>
  );
}
