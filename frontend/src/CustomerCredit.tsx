import { useState } from "react";
import { AlertTriangle, Banknote, Plus, ShoppingCart, X } from "lucide-react";
import { api, errMsg, money, num, useApp, useFetch, modalStore } from "./App";
import { MoneyField } from "./StockInputs";
import { CustomerPicker, custParty, emptyCust, useCustomerInfo, type CustPick } from "./CustomerPicker";
const DEPOSIT_METHODS = (fr: boolean): [string, string][] => [
  ["cash", fr ? "Espèces" : "نقداً"],
  ["orange", "Orange Money"],
  ["moov", "Moov Money"],
  ["wave", "Wave"],
];
export function CustomerCreditPage({ t, lang, setModal }: any) {
  const { user, refresh } = useApp();
  const fr = lang === "fr";
  const isOwner = user?.role === "OWNER";
  const [tab, setTab] = useState<"credits" | "deposits">("credits");
  const [selectedCust, setSelectedCust] = useState<number | null>(null);
  const [cancelTarget, setCancelTarget] = useState<any>(null);
  const [cancelPw, setCancelPw] = useState("");
  const [cancelMethod, setCancelMethod] = useState("cash");
  const [cancelReason, setCancelReason] = useState("");
  const [cancelErr, setCancelErr] = useState("");
  const [cancelBusy, setCancelBusy] = useState(false);

  const { data: debts } = useFetch<any>("/finance/debts?direction=RECEIVABLE");
  const { data: accounts } = useFetch<any[]>("/finance/customer-accounts");
  const { data: history } = useFetch<any>(selectedCust ? `/finance/customers/${selectedCust}/history` : null);

  const credits = debts?.items || [];
  const held = (accounts || []).filter((a) => num(a.deposit_balance) > 0);
  const totalHeld = held.reduce((s, a) => s + num(a.deposit_balance), 0);
  const open = (type: string) => {
    modalStore.data = null;
    setModal(type);
  };

  const kindLabel = (k: string) =>
    ({
      DEPOSIT: fr ? "Avance reçue" : "سلفة مستلمة",
      APPLY: fr ? "Utilisée sur commande" : "مستخدمة في طلب",
      CANCEL: fr ? "Avance annulée" : "سلفة ملغاة",
      REFUND: fr ? "Remboursée" : "مستردة",
      VOID_RETURN: fr ? "Restituée (annulation facture)" : "مُعادة (إلغاء فاتورة)",
    } as Record<string, string>)[k] || k;

  const submitCancel = async (e: any) => {
    e.preventDefault();
    if (!cancelTarget) return;
    setCancelBusy(true);
    setCancelErr("");
    try {
      await api.post("/finance/customer-deposits/cancel", {
        customer_id: cancelTarget.customer_id,
        entry_id: cancelTarget.entry_id || null,
        method: cancelMethod,
        reason: cancelReason || null,
        admin_password: cancelPw,
      });
      setCancelTarget(null);
      setCancelPw("");
      setCancelReason("");
      refresh();
    } catch (x) {
      setCancelErr(errMsg(x));
    } finally {
      setCancelBusy(false);
    }
  };

  return (
    <>
      <div className="page-heading row">
        <div>
          <h1>{fr ? "Crédits & avances clients" : "ديون وسلف العملاء"}</h1>
          <p>
            {fr
              ? "Enregistrez ce que le client a pris à crédit, ou l’argent qu’il laisse à la boutique."
              : "سجّل ما أخذه العميل بالدين أو المبلغ الذي تركه لدى المتجر."}
          </p>
        </div>
        <div className="action-group">
          <button className="btn secondary" onClick={() => open("deposit")}>
            <Banknote size={18} />
            {fr ? "Avance client" : "سلفة عميل"}
          </button>
          {(isOwner || user?.can_sell_credit) && (
            <button className="btn primary" onClick={() => open("credit")}>
              <Plus size={18} />
              {fr ? "Crédit client" : "دين عميل"}
            </button>
          )}
        </div>
      </div>
      <div className="tabs">
        <button className={tab === "credits" ? "active" : ""} onClick={() => setTab("credits")}>
          {fr ? "Clients me doivent" : "العملاء مدينون لي"}
          <span>{money(num(debts?.total_receivable), lang)}</span>
        </button>
        <button className={tab === "deposits" ? "active" : ""} onClick={() => setTab("deposits")}>
          {fr ? "Avances détenues" : "السلف المحفوظة"}
          <span>{money(totalHeld, lang)}</span>
        </button>
      </div>
      <section className="card table-card">
        <div className="people-list">
          {tab === "credits" &&
            credits.map((r: any) => (
              <div className="person-row" key={r.id}>
                <div className="person-avatar">
                  {r.party_name.split(" ").map((x: string) => x[0]).join("").slice(0, 2)}
                </div>
                <div className="person-name">
                  <b>{r.party_name}</b>
                  <small>{r.phone || ""}</small>
                  {r.items?.length > 0 && <small>{r.items.join(" · ")}</small>}
                  <small>
                    {new Date(r.created_at).toLocaleDateString(lang === "ar" ? "ar-MA" : "fr-FR")}
                    {r.recorded_by ? ` · ${r.recorded_by}` : ""}
                  </small>
                </div>
                <div>
                  <small>{fr ? "Dette initiale" : "الدين الأصلي"}</small>
                  <b>{money(num(r.original_amount), lang)}</b>
                </div>
                <div>
                  <small>{t.remaining}</small>
                  <strong>{money(num(r.balance), lang)}</strong>
                </div>
                <button
                  className="btn small secondary"
                  onClick={() => {
                    modalStore.data = { debt: r };
                    setModal("payment");
                  }}
                >
                  {t.recordPayment}
                </button>
              </div>
            ))}
          {tab === "deposits" &&
            held.map((a: any) => (
              <div className="person-row" key={a.customer_id}>
                <div className="person-avatar">
                  {a.name.split(" ").map((x: string) => x[0]).join("").slice(0, 2)}
                </div>
                <div className="person-name">
                  <b>{a.name}</b>
                  <small>{a.phone || ""}</small>
                </div>
                <div>
                  <small>{fr ? "Doit à la boutique" : "مدين للمتجر"}</small>
                  <b>{money(num(a.owed), lang)}</b>
                </div>
                <div>
                  <small>{fr ? "Avance détenue" : "السلفة المحفوظة"}</small>
                  <strong>{money(num(a.deposit_balance), lang)}</strong>
                </div>
                <div className="action-group">
                  <button
                    type="button"
                    className="btn small secondary"
                    onClick={() => setSelectedCust(selectedCust === a.customer_id ? null : a.customer_id)}
                  >
                    {fr ? "Historique" : "السجل"}
                  </button>
                  {isOwner && num(a.deposit_balance) > 0 && (
                    <button
                      type="button"
                      className="btn small secondary"
                      onClick={() => {
                        setCancelTarget({ customer_id: a.customer_id, name: a.name, avail: num(a.deposit_balance) });
                        setCancelMethod("cash");
                        setCancelPw("");
                        setCancelReason("");
                        setCancelErr("");
                      }}
                    >
                      {fr ? "Annuler l’avance" : "إلغاء السلفة"}
                    </button>
                  )}
                </div>
              </div>
            ))}
          {((tab === "credits" && credits.length === 0) || (tab === "deposits" && held.length === 0)) && (
            <p className="muted" style={{ padding: 18 }}>
              {fr ? "Rien à afficher pour le moment." : "لا شيء لعرضه حالياً."}
            </p>
          )}
        </div>
      </section>
      {tab === "deposits" && selectedCust && history && (
        <section className="card">
          <div className="card-title">
            <h3>
              {fr ? "Historique des avances · " : "سجل السلف · "}
              {history.customer?.name}
            </h3>
          </div>
          <div className="people-list">
            {(history.deposits || []).map((e: any) => (
              <div className="person-row" key={e.id}>
                <div className="person-name">
                  <b>{kindLabel(e.kind)}</b>
                  <small>
                    {new Date(e.created_at).toLocaleString(lang === "ar" ? "ar-MA" : "fr-FR")} · {e.by}
                    {e.note ? ` · ${e.note}` : ""}
                  </small>
                </div>
                <strong>{money(num(e.amount), lang)}</strong>
              </div>
            ))}
          </div>
        </section>
      )}
      {cancelTarget && (
        <div className="modal-layer">
          <div className="modal-backdrop" onClick={() => setCancelTarget(null)} />
          <div className="modal">
            <div className="modal-head">
              <div>
                <span>
                  <AlertTriangle />
                </span>
                <h2>{fr ? "Annuler l’avance inutilisée" : "إلغاء السلفة غير المستخدمة"}</h2>
              </div>
              <button onClick={() => setCancelTarget(null)}>
                <X />
              </button>
            </div>
            <form onSubmit={submitCancel}>
              <p className="muted">
                <b>{cancelTarget.name}</b> · {fr ? "Avance disponible" : "السلفة المتاحة"}:{" "}
                <b>{money(cancelTarget.avail, lang)}</b>
              </p>
              <label className="field">
                <span>{fr ? "Mode de remboursement" : "طريقة الاسترداد"}</span>
                <div className="select-wrap">
                  <select value={cancelMethod} onChange={(e) => setCancelMethod(e.target.value)}>
                    {DEPOSIT_METHODS(fr).map((m: [string, string]) => (
                      <option key={m[0]} value={m[0]}>
                        {m[1]}
                      </option>
                    ))}
                  </select>
                </div>
              </label>
              <label className="field">
                <span>{fr ? "Motif (optionnel)" : "السبب (اختياري)"}</span>
                <div className="input-wrap">
                  <input value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} />
                </div>
              </label>
              <label className="field">
                <span>{fr ? "Mot de passe administrateur" : "كلمة مرور المدير"}</span>
                <div className="input-wrap">
                  <input type="password" required value={cancelPw} onChange={(e) => setCancelPw(e.target.value)} />
                </div>
              </label>
              {cancelErr && (
                <p className="form-error">
                  <AlertTriangle size={15} />
                  {cancelErr}
                </p>
              )}
              <div className="modal-actions">
                <button type="button" className="btn secondary" onClick={() => setCancelTarget(null)}>
                  {t.back}
                </button>
                <button className="btn primary" disabled={cancelBusy}>
                  {fr ? "Confirmer l’annulation" : "تأكيد الإلغاء"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
export function CustomerCreditForm({ type, t, lang, close, notify }: any) {
  const { user, refresh } = useApp();
  const fr = lang === "fr";
  const isCredit = type === "credit";
  const canCredit = user?.role === "OWNER" || !!user?.can_sell_credit;
  const [cust, setCust] = useState<CustPick>(emptyCust);
  const [f, setF] = useState({ label: "", qty: "1", unit: "", price: "", amount: "", paid: "", method: "cash", note: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ref] = useState(() => crypto.randomUUID());
  const info = useCustomerInfo(cust.id);
  const set = (k: string) => (e: any) => setF((x) => ({ ...x, [k]: e.target.value }));
  const qty = Number(f.qty.replace(",", ".")) || 0;
  const total = qty * (Number(f.price) || 0);
  const paid = Number(f.paid) || 0;
  const blocked = isCredit && !canCredit;

  const submit = async (e: any) => {
    e.preventDefault();
    setErr("");
    if (!cust.id) return setErr(fr ? "Sélectionnez ou créez un client." : "اختر عميلاً أو أنشئ واحداً.");
    if (cust.id === "new" && (!cust.name.trim() || !cust.phone.trim()))
      return setErr(fr ? "Nom et téléphone du client obligatoires." : "اسم العميل وهاتفه إلزاميان.");
    setBusy(true);
    try {
      if (isCredit) {
        if (total <= 0) throw new Error(fr ? "Indiquez le prix et la quantité." : "أدخل السعر والكمية.");
        if (paid >= total) throw new Error(fr ? "L’acompte couvre déjà tout : ce n’est pas un crédit." : "الدفعة تغطي كل المبلغ.");
        await api.post("/finance/customer-credit", {
          ...custParty(cust),
          lines: [{ label: f.label.trim() || null, unit_name: f.unit.trim() || "pièce", quantity: String(qty), unit_price: f.price }],
          paid_amount: f.paid || null,
          paid_method: f.method,
          note: f.note.trim() || null,
          client_ref: ref,
        });
      } else {
        await api.post("/finance/customer-deposits", {
          ...custParty(cust),
          amount: f.amount,
          method: f.method,
          note: f.note.trim() || null,
        });
      }
      refresh();
      notify(isCredit ? (fr ? "Crédit enregistré" : "تم تسجيل الدين") : fr ? "Avance enregistrée" : "تم تسجيل السلفة");
      close();
    } catch (x: any) {
      setErr(x?.message || "Erreur");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-layer">
      <div className="modal-backdrop" onClick={close} />
      <div className="modal">
        <div className="modal-head">
          <div>
            <span>{isCredit ? <ShoppingCart /> : <Banknote />}</span>
            <h2>{isCredit ? (fr ? "Crédit client" : "دين عميل") : fr ? "Avance client" : "سلفة عميل"}</h2>
          </div>
          <button type="button" onClick={close}>
            <X />
          </button>
        </div>
        <form onSubmit={submit}>
          <CustomerPicker lang={lang} value={cust} onChange={setCust} allowNone={false} phoneRequired label={fr ? "Client" : "العميل"} />
          {isCredit && cust.id && cust.id !== "new" && info.advance > 0 && (
            <p className="muted">
              {fr
                ? `Ce client a une avance de ${money(info.advance, lang)}. Pour la déduire, enregistrez ensuite un paiement « Avance du client » sur sa dette.`
                : `لدى هذا العميل سلفة ${money(info.advance, lang)}. لخصمها سجّل دفعة «سلفة العميل» على دينه.`}
            </p>
          )}
          {isCredit ? (
            <>
              <label className="field">
                <span>{fr ? "Article(s) pris" : "المنتج"}</span>
                <div className="input-wrap">
                  <input placeholder="Article Divers" value={f.label} onChange={set("label")} />
                </div>
              </label>
              <div className="form-grid">
                <label className="field">
                  <span>{t.quantity}</span>
                  <div className="input-wrap">
                    <input required inputMode="decimal" value={f.qty} onChange={set("qty")} />
                  </div>
                </label>
                <label className="field">
                  <span>{fr ? "Unité" : "الوحدة"}</span>
                  <div className="input-wrap">
                    <input placeholder="pièce" value={f.unit} onChange={set("unit")} />
                  </div>
                </label>
              </div>
              <MoneyField label={fr ? "Prix unitaire" : "سعر الوحدة"} value={f.price} onChange={(x: string) => setF((s) => ({ ...s, price: x }))} />
              <MoneyField label={fr ? "Acompte payé maintenant (optionnel)" : "دفعة مقدمة الآن (اختياري)"} required={false} value={f.paid} onChange={(x: string) => setF((s) => ({ ...s, paid: x }))} />
              <p className="muted">
                <b>{t.total}: {money(total, lang)}</b> · {fr ? "Reste dû (dette)" : "المتبقي (دين)"}: <b>{money(Math.max(0, total - paid), lang)}</b>
              </p>
            </>
          ) : (
            <MoneyField label={fr ? "Montant de l’avance" : "مبلغ السلفة"} value={f.amount} onChange={(x: string) => setF((s) => ({ ...s, amount: x }))} />
          )}
          {(!isCredit || paid > 0) && (
            <label className="field">
              <span>{isCredit ? (fr ? "Acompte payé en" : "الدفعة بواسطة") : fr ? "Reçu en" : "مستلم بواسطة"}</span>
              <div className="select-wrap">
                <select value={f.method} onChange={set("method")}>
                  {DEPOSIT_METHODS(fr).map((m) => (
                    <option key={m[0]} value={m[0]}>{m[1]}</option>
                  ))}
                </select>
              </div>
            </label>
          )}
          <label className="field">
            <span>{fr ? "Note (optionnel)" : "ملاحظة (اختياري)"}</span>
            <div className="input-wrap">
              <input value={f.note} onChange={set("note")} />
            </div>
          </label>
          {blocked && (
            <p className="form-error">
              <AlertTriangle size={15} />
              {fr ? "Le propriétaire ne vous a pas autorisé à vendre à crédit." : "لم يسمح لك المالك بالبيع بالدين."}
            </p>
          )}
          {err && (
            <p className="form-error">
              <AlertTriangle size={15} />
              {err}
            </p>
          )}
          <div className="modal-actions">
            <button type="button" className="btn secondary" onClick={close}>{t.back}</button>
            <button className="btn primary" disabled={busy || blocked}>{t.save}</button>
          </div>
        </form>
      </div>
    </div>
  );
}