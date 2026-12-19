import { useRef, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "./api";

export const BASE_UNITS = ["Pièce", "Kg", "Litre", "Paquet"];
const PACK_NAMES = ["Carton", "Boîte", "Paquet", "Sachet", "Sac", "Pack"];
const QUICK_COUNTS = ["6", "10", "12", "20", "24", "50", "100"];
const OTHER = "__other";

const toNum = (s: string) => Number(String(s).replace(",", ".")) || 0;
const nf = (n: number) => new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 }).format(n);

/** Keep only digits and one decimal point (max 2 decimals). The form state stays a clean "20000". */
export const cleanMoney = (s: string) => {
  let t = s.replace(/,/g, ".").replace(/[^\d.]/g, "");
  const k = t.indexOf(".");
  if (k >= 0) t = t.slice(0, k + 1) + t.slice(k + 1).replace(/\./g, "").slice(0, 2);
  return t.replace(/^0+(?=\d)/, "");
};
/** "20000" -> "20 000" (narrow no-break space, same as the rest of the app). */
export const groupDigits = (raw: string) => {
  if (!raw) return "";
  const [int, dec] = raw.split(".");
  const g = int.replace(/\B(?=(\d{3})+(?!\d))/g, "\u202F");
  return dec !== undefined ? `${g}.${dec}` : g;
};

/** Price / amount input that shows 20 000 while typing; onChange receives the clean string "20000". */
export function MoneyField({ label, icon, value, onChange, required = true, placeholder = "0" }: any) {
  return (
    <label className="field">
      <span>{label}</span>
      <div className="input-wrap">
        {icon}
        <input
          required={required}
          inputMode="decimal"
          dir="ltr"
          placeholder={placeholder}
          value={groupDigits(value || "")}
          onChange={(e) => onChange(cleanMoney(e.target.value))}
        />
      </div>
    </label>
  );
}

function PackName({ fr, name, onChange }: { fr: boolean; name: string; onChange: (n: string) => void }) {
  const [custom, setCustom] = useState(false);
  const isCustom = custom || (name !== "" && !PACK_NAMES.includes(name));
  return (
    <>
      <label className="field">
        <span>{fr ? "Conditionnement" : "التعبئة"}</span>
        <div className="select-wrap">
          <select
            value={isCustom ? OTHER : name}
            onChange={(e) => {
              if (e.target.value === OTHER) {
                setCustom(true);
                onChange("");
              } else {
                setCustom(false);
                onChange(e.target.value);
              }
            }}
          >
            <option value="">—</option>
            {PACK_NAMES.map((n) => (
              <option key={n} value={n}>{n}</option>
            ))}
            <option value={OTHER}>{fr ? "Autre…" : "أخرى…"}</option>
          </select>
        </div>
      </label>
      {isCustom && (
        <label className="field">
          <span>{fr ? "Nom" : "الاسم"}</span>
          <div className="input-wrap">
            <input value={name} onChange={(e) => onChange(e.target.value)} />
          </div>
        </label>
      )}
    </>
  );
}

function CountPicker({ label, count, onCount }: { label: string; count: string; onCount: (v: string) => void }) {
  return (
    <div className="field">
      <span>{label}</span>
      <div className="input-wrap">
        <input inputMode="decimal" dir="ltr" placeholder="0" value={count} onChange={(e) => onCount(cleanMoney(e.target.value))} />
      </div>
      <div className="category-pills">
        {QUICK_COUNTS.map((c) => (
          <button type="button" key={c} className={count === c ? "active" : ""} onClick={() => onCount(c)}>
            {c}
          </button>
        ))}
      </div>
    </div>
  );
}

const noEnter = (e: any) => {
  if (e.key === "Enter") e.preventDefault(); // Enter here must not submit the whole product form
};

type Row = { id: number; name: string; count: string; inner: number; price: string };

/** New product: "1 Carton contient 20 Paquets". Each packaging also gets its own wholesale price.
 *  Emits "Paquet=10=1000, Carton=200=18000" (price part optional). */
export function PackagingBuilder({
  lang,
  baseUnit,
  basePrice = 0,
  onChange,
}: {
  lang: string;
  baseUnit: string;
  basePrice?: number;
  onChange: (units: string) => void;
}) {
  const fr = lang === "fr";
  const [rows, setRows] = useState<Row[]>([]);
  const seq = useRef(0);
  const base = baseUnit || (fr ? "unité" : "وحدة");
  const factors = (rs: Row[]) => {
    const f: number[] = [];
    rs.forEach((r, i) => {
      f[i] = toNum(r.count) * (r.inner >= 0 && r.inner < i ? f[r.inner] : 1);
    });
    return f;
  };
  const emit = (rs: Row[]) => {
    setRows(rs);
    const f = factors(rs);
    onChange(
      rs
        .map((r, i) => ({ name: r.name.trim(), factor: +f[i].toFixed(3), price: r.price }))
        .filter((x) => x.name && x.factor > 0)
        .map((x) => `${x.name}=${x.factor}${x.price ? `=${x.price}` : ""}`)
        .join(", "),
    );
  };
  const patch = (i: number, p: Partial<Row>) => emit(rows.map((r, j) => (j === i ? { ...r, ...p } : r)));
  const remove = (k: number) =>
    emit(rows.filter((_, i) => i !== k).map((r) => ({ ...r, inner: r.inner === k ? -1 : r.inner > k ? r.inner - 1 : r.inner })));
  const add = () =>
    emit([...rows, { id: ++seq.current, name: "", count: "", inner: rows.length ? rows.length - 1 : -1, price: "" }]);
  const f = factors(rows);
  return (
    <div style={{ display: "grid", gap: 10 }} onKeyDown={noEnter}>
      <span className="muted">
        <b>{fr ? "Conditionnements et prix en gros (facultatif)" : "التعبئات وأسعار الجملة (اختياري)"}</b>
        {" · "}
        {fr
          ? "Ex. : 1 Carton contient 12 Pièces et se vend 2 000 FCFA. Sans prix en gros : prix au détail × quantité."
          : "مثال: الكرتون يحتوي 12 قطعة ويُباع بـ 2000. بدون سعر الجملة: سعر التجزئة × الكمية."}
      </span>
      {rows.map((r, i) => (
        <div key={r.id} style={{ border: "1px solid var(--line)", borderRadius: 12, padding: 12, display: "grid", gap: 8 }}>
          <PackName fr={fr} name={r.name} onChange={(n) => patch(i, { name: n })} />
          <label className="field">
            <span>{fr ? "Il contient des…" : "يحتوي على…"}</span>
            <div className="select-wrap">
              <select value={r.inner} onChange={(e) => patch(i, { inner: Number(e.target.value) })}>
                <option value={-1}>{base}</option>
                {rows.slice(0, i).map((x, j) => (
                  <option key={x.id} value={j}>{x.name || `#${j + 1}`}</option>
                ))}
              </select>
            </div>
          </label>
          <CountPicker label={fr ? "Combien ?" : "كم العدد؟"} count={r.count} onCount={(c) => patch(i, { count: c })} />
          <MoneyField
            label={fr ? `Prix de vente d’1 ${r.name || "…"} (en gros)` : `سعر بيع 1 ${r.name || "…"} (جملة)`}
            required={false}
            value={r.price}
            onChange={(x: string) => patch(i, { price: x })}
          />
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <small className="muted">
              {f[i] > 0 ? <b>1 {r.name || "…"} = {nf(f[i])} {base}</b> : ""}
              {f[i] > 0 && basePrice > 0 ? ` · ${fr ? "au détail ce serait" : "بالتجزئة يساوي"} ${nf(f[i] * basePrice)} FCFA` : ""}
            </small>
            <button type="button" className="icon-only" aria-label="remove" onClick={() => remove(i)}>
              <Trash2 size={16} />
            </button>
          </div>
        </div>
      ))}
      <button type="button" className="btn small secondary" onClick={add}>
        <Plus size={15} />
        {fr ? "Ajouter un conditionnement (carton, sachet…)" : "إضافة تعبئة (كرتون، كيس…)"}
      </button>
    </div>
  );
}

/** Edit an existing product (owner): each packaging = name, how many base units, wholesale price.
 *  Value / emitted format: "Carton=12=2000, Sac 10kg=10=8500" (price part optional). */
export function UnitPricesEditor({
  lang,
  baseUnit,
  basePrice,
  value,
  onChange,
}: {
  lang: string;
  baseUnit: string;
  basePrice: number;
  value: string;
  onChange: (units: string) => void;
}) {
  const fr = lang === "fr";
  type URow = { id: number; name: string; factor: string; price: string };
  const parse = (s: string): URow[] =>
    s
      .split(/[,;\n]/)
      .map((x) => x.trim())
      .filter(Boolean)
      .map((x, i) => {
        const [name, factor, price] = x.split("=").map((y) => y.trim());
        return { id: i + 1, name: name || "", factor: factor || "", price: price || "" };
      });
  const [rows, setRows] = useState<URow[]>(() => parse(value));
  const seq = useRef(rows.length);
  const cleanFactor = (s: string) => {
    let t = s.replace(/,/g, ".").replace(/[^\d.]/g, "");
    const k = t.indexOf(".");
    if (k >= 0) t = t.slice(0, k + 1) + t.slice(k + 1).replace(/\./g, "").slice(0, 3);
    return t;
  };
  const emit = (rs: URow[]) => {
    setRows(rs);
    onChange(
      rs
        .filter((r) => r.name.trim() && toNum(r.factor) > 0)
        .map((r) => `${r.name.trim()}=${toNum(r.factor)}${r.price ? `=${r.price}` : ""}`)
        .join(", "),
    );
  };
  const patch = (id: number, p: Partial<URow>) => emit(rows.map((r) => (r.id === id ? { ...r, ...p } : r)));
  const base = baseUnit || (fr ? "unité" : "وحدة");
  return (
    <div style={{ display: "grid", gap: 10 }} onKeyDown={noEnter}>
      <span className="muted">
        <b>{fr ? "Conditionnements et prix en gros" : "التعبئات وأسعار الجملة"}</b>
        {" · "}
        {fr
          ? "Sans prix en gros : prix au détail × quantité. Toute modification demande le mot de passe administrateur."
          : "بدون سعر الجملة: سعر التجزئة × الكمية. أي تعديل يتطلب كلمة مرور المدير."}
      </span>
      {rows.map((r) => {
        const fa = toNum(r.factor);
        return (
          <div key={r.id} style={{ border: "1px solid var(--line)", borderRadius: 12, padding: 12, display: "grid", gap: 8 }}>
            <div className="form-grid">
              <label className="field">
                <span>{fr ? "Nom (Carton, Sac 10 kg…)" : "الاسم (كرتون، كيس 10 كغ…)"}</span>
                <div className="input-wrap">
                  <input value={r.name} onChange={(e) => patch(r.id, { name: e.target.value })} />
                </div>
              </label>
              <label className="field">
                <span>{fr ? `Contient combien de ${base} ?` : `كم ${base} يحتوي؟`}</span>
                <div className="input-wrap">
                  <input
                    inputMode="decimal"
                    dir="ltr"
                    placeholder="12"
                    value={r.factor}
                    onChange={(e) => patch(r.id, { factor: cleanFactor(e.target.value) })}
                  />
                </div>
              </label>
            </div>
            <MoneyField
              label={fr ? `Prix de vente d’1 ${r.name || "…"} (en gros)` : `سعر بيع 1 ${r.name || "…"} (جملة)`}
              required={false}
              value={r.price}
              onChange={(x: string) => patch(r.id, { price: x })}
            />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <small className="muted">
                {fa > 0 ? <b>1 {r.name || "…"} = {nf(fa)} {base}</b> : ""}
                {fa > 0 && basePrice > 0 ? ` · ${fr ? "au détail ce serait" : "بالتجزئة يساوي"} ${nf(fa * basePrice)} FCFA` : ""}
              </small>
              <button type="button" className="icon-only" aria-label="remove" onClick={() => emit(rows.filter((x) => x.id !== r.id))}>
                <Trash2 size={16} />
              </button>
            </div>
          </div>
        );
      })}
      <button
        type="button"
        className="btn small secondary"
        onClick={() => emit([...rows, { id: ++seq.current, name: "", factor: "", price: "" }])}
      >
        <Plus size={15} />
        {fr ? "Ajouter un conditionnement" : "إضافة تعبئة"}
      </button>
    </div>
  );
}

/** Receive stock on an EXISTING product that lacks the packaging (e.g. Carton). Calls POST /products/{id}/units.
 *  Only the owner (canPrice) can also set the wholesale price. */
export function AddPackagingForm({
  lang,
  product,
  onAdded,
  canPrice = false,
}: {
  lang: string;
  product: any;
  onAdded: (name: string) => void;
  canPrice?: boolean;
}) {
  const fr = lang === "fr";
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [count, setCount] = useState("");
  const [inner, setInner] = useState("");
  const [price, setPrice] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const units: any[] = product.units || [];
  const innerName = inner || product.base_unit;
  const innerUnit = units.find((u) => u.name === innerName);
  const factor = +(toNum(count) * (Number(innerUnit?.factor) || 1)).toFixed(3);
  const save = async () => {
    setBusy(true);
    setErr("");
    try {
      await api.post(`/products/${product.id}/units`, {
        name: name.trim(),
        factor: String(factor),
        price: canPrice && price ? price : null,
      });
      onAdded(name.trim());
      setOpen(false);
      setName("");
      setCount("");
      setInner("");
      setPrice("");
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  if (!open)
    return (
      <button type="button" className="btn small secondary" onClick={() => setOpen(true)}>
        <Plus size={15} />
        {fr ? "Ajouter un conditionnement (carton, sachet…)" : "إضافة تعبئة (كرتون، كيس…)"}
      </button>
    );
  return (
    <div style={{ border: "1px solid var(--line)", borderRadius: 12, padding: 12, display: "grid", gap: 8 }} onKeyDown={noEnter}>
      <PackName fr={fr} name={name} onChange={setName} />
      <label className="field">
        <span>{fr ? "Il contient des…" : "يحتوي على…"}</span>
        <div className="select-wrap">
          <select value={innerName} onChange={(e) => setInner(e.target.value)}>
            {units.map((u) => (
              <option key={u.name} value={u.name}>{u.name}</option>
            ))}
          </select>
        </div>
      </label>
      <CountPicker label={fr ? "Combien ?" : "كم العدد؟"} count={count} onCount={setCount} />
      {canPrice && (
        <MoneyField
          label={fr ? `Prix de vente d’1 ${name.trim() || "…"} (en gros, optionnel)` : `سعر بيع 1 ${name.trim() || "…"} (جملة، اختياري)`}
          required={false}
          value={price}
          onChange={setPrice}
        />
      )}
      {factor > 0 && name.trim() && (
        <small className="muted">
          <b>1 {name.trim()} = {nf(factor)} {product.base_unit}</b>
          {Number(product.price) > 0 ? ` · ${fr ? "au détail ce serait" : "بالتجزئة يساوي"} ${nf(factor * Number(product.price))} FCFA` : ""}
        </small>
      )}
      {err && <p className="form-error">{err}</p>}
      <div style={{ display: "flex", gap: 8 }}>
        <button type="button" className="btn small secondary" onClick={() => setOpen(false)}>
          {fr ? "Annuler" : "إلغاء"}
        </button>
        <button type="button" className="btn small primary" disabled={busy || !name.trim() || !(factor > 0)} onClick={save}>
          {fr ? "Ajouter" : "إضافة"}
        </button>
      </div>
    </div>
  );
}

export function PhotoPicker({ value, onChange, fr }: any) {
  const pick = (f?: File) => {
    if (!f) return;
    const img = new Image();
    img.onload = () => {
      const s = 320;
      const r = Math.min(1, s / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * r);
      c.height = Math.round(img.height * r);
      c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
      onChange(c.toDataURL("image/jpeg", 0.8));
      URL.revokeObjectURL(img.src);
    };
    img.src = URL.createObjectURL(f);
  };
  return (
    <div className="field">
      <span>{fr ? "Photo du produit (optionnel)" : "صورة المنتج (اختياري)"}</span>
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        {value && <img src={value} alt="" style={{ width: 72, height: 72, objectFit: "cover", borderRadius: 10 }} />}
        <label className="btn secondary" style={{ cursor: "pointer" }}>
          {value ? (fr ? "Changer la photo" : "تغيير الصورة") : fr ? "Ajouter une photo" : "إضافة صورة"}
          <input type="file" accept="image/*" style={{ display: "none" }} onChange={(e) => pick(e.target.files?.[0])} />
        </label>
      </div>
    </div>
  );
}
