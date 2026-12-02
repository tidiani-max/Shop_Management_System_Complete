import { num } from "./api";
import { useFetch } from "./ctx";

export type CustPick = { id: string; name: string; phone: string; detail: string };
export const emptyCust: CustPick = { id: "", name: "", phone: "", detail: "" };

export const custFullName = (c: CustPick) =>
  c.detail.trim() ? `${c.name.trim()} (${c.detail.trim()})` : c.name.trim();

export const custParty = (c: CustPick) =>
  c.id && c.id !== "new"
    ? { customer_id: Number(c.id) }
    : { customer_name: custFullName(c), customer_phone: c.phone.trim() };

const fmt = (n: number) => `${new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 }).format(n)} FCFA`;

export function useCustomerInfo(id: string) {
  const { data } = useFetch<any[]>(id && id !== "new" ? "/finance/customer-accounts" : null);
  const row = (data || []).find((a: any) => String(a.customer_id) === id);
  return { owed: num(row?.owed), advance: num(row?.deposit_balance) };
}

export function CustomerPicker({ lang, value, onChange, label, allowNone = true, phoneRequired = false }: any) {
  const fr = lang === "fr";
  const { data: custs } = useFetch<any[]>("/customers");
  const { data: accts } = useFetch<any[]>("/finance/customer-accounts");
  const bal: Record<string, any> = {};
  (accts || []).forEach((a: any) => (bal[String(a.customer_id)] = a));
  const cur = value.id && value.id !== "new" ? bal[value.id] : null;
  const patch = (p: Partial<CustPick>) => onChange({ ...value, ...p });
  const tag = (id: number) => {
    const b = bal[String(id)];
    if (!b) return "";
    return (
      (num(b.owed) > 0 ? ` · ${fr ? "dette" : "دين"} ${fmt(num(b.owed))}` : "") +
      (num(b.deposit_balance) > 0 ? ` · ${fr ? "avance" : "سلفة"} ${fmt(num(b.deposit_balance))}` : "")
    );
  };
  const dup =
    value.id === "new" && value.name.trim()
      ? (custs || []).filter((c: any) => c.name.trim().toLowerCase() === value.name.trim().toLowerCase())
      : [];
  return (
    <>
      <label className="field">
        <span>{label}</span>
        <div className="select-wrap">
          <select value={value.id} onChange={(e) => onChange({ ...emptyCust, id: e.target.value })}>
            <option value="">
              {allowNone ? (fr ? "— Aucun client —" : "— بدون عميل —") : fr ? "— Choisir un client —" : "— اختر عميلاً —"}
            </option>
            {(custs || []).map((c: any) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
                {c.phone ? ` · ${c.phone}` : ""}
                {tag(c.id)}
              </option>
            ))}
            <option value="new">{fr ? "+ Nouveau client" : "+ عميل جديد"}</option>
          </select>
        </div>
      </label>
      {value.id === "new" && (
        <>
          <div className="form-grid">
            <label className="field">
              <span>{fr ? "Nom du client" : "اسم العميل"}</span>
              <div className="input-wrap">
                <input required value={value.name} onChange={(e) => patch({ name: e.target.value })} />
              </div>
            </label>
            <label className="field">
              <span>{fr ? "Téléphone" : "الهاتف"}{phoneRequired ? " *" : ""}</span>
              <div className="input-wrap">
                <input required={phoneRequired} dir="ltr" value={value.phone} onChange={(e) => patch({ phone: e.target.value })} />
              </div>
            </label>
          </div>
          <label className="field">
            <span>{fr ? "Détail (quartier, famille, boutique…) — optionnel" : "تفاصيل (حي، عائلة، متجر…) — اختياري"}</span>
            <div className="input-wrap">
              <input value={value.detail} onChange={(e) => patch({ detail: e.target.value })} />
            </div>
          </label>
          {dup.length > 0 && (
            <p className="form-error">
              <span>
                {fr
                  ? `Un client « ${dup[0].name} » existe déjà${dup[0].phone ? ` (${dup[0].phone})` : ""}. Choisissez-le dans la liste, ou ajoutez un détail / un autre téléphone.`
                  : `يوجد عميل بهذا الاسم. اختره من القائمة أو أضف تفصيلاً / هاتفاً آخر.`}
              </span>
            </p>
          )}
        </>
      )}
      {cur && (num(cur.deposit_balance) > 0 || num(cur.owed) > 0) && (
        <p className="muted">
          {num(cur.deposit_balance) > 0 && <b>{fr ? "Avance détenue" : "سلفة محفوظة"}: {fmt(num(cur.deposit_balance))} </b>}
          {num(cur.owed) > 0 && <b>{fr ? "Dette actuelle" : "دين حالي"}: {fmt(num(cur.owed))}</b>}
        </p>
      )}
    </>
  );
}