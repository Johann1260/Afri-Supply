import React, { useEffect, useState } from "react";
import { Plus, Trash } from "@phosphor-icons/react";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/card";
import { Button } from "../ui/button";
import { Input } from "../ui/input";
import { deliveryAPI } from "../../lib/api";
import { useLocale } from "../../context/LocaleContext";
import { toast } from "sonner";

const OTHER = "*";
const blank = (city = "") => ({ city, fee: "", lead_days: "" });

/** Grille de livraison du fournisseur : une ligne par ville, plus « autres villes ». */
export default function DeliveryRatesCard() {
  const { t } = useLocale();
  const [cities, setCities] = useState([]);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    Promise.all([deliveryAPI.cities(), deliveryAPI.myRates()])
      .then(([c, r]) => {
        setCities(c.data?.cities || []);
        const list = (r.data || []).map((x) => ({ city: x.city, fee: String(x.fee), lead_days: x.lead_days ?? "" }));
        setRows(list.length ? list : [blank("Douala"), blank(OTHER)]);
      })
      .catch(() => toast.error(t("common.error")))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const set = (i, field, value) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, [field]: value } : r)));

  const save = async () => {
    const rates = rows
      .filter((r) => r.city.trim() && r.fee !== "")
      .map((r) => ({ city: r.city.trim(), fee: Number(r.fee), lead_days: r.lead_days === "" ? null : Number(r.lead_days) }));
    setSaving(true);
    try {
      await deliveryAPI.setMyRates(rates);
      toast.success(t("delivery.rates.saved"));
    } catch (e) {
      const d = e.response?.data?.detail;
      toast.error(typeof d === "string" ? d : t("common.error"));
    } finally {
      setSaving(false);
    }
  };

  const filled = rows.some((r) => r.city.trim() && r.fee !== "");
  const addCity = () => setRows((rs) => [...rs.filter((r) => r.city !== OTHER), blank(), ...rs.filter((r) => r.city === OTHER)]);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">{t("delivery.rates.title")}</CardTitle>
        <p className="text-sm text-slate-500">{t("delivery.rates.sub")}</p>
      </CardHeader>
      <CardContent className="space-y-3">
        {loading ? (
          <p className="text-sm text-slate-400">...</p>
        ) : (
          <>
            {!filled && <p className="text-sm text-orange-700 bg-orange-50 rounded p-2">{t("delivery.rates.empty")}</p>}
            <div className="hidden sm:grid grid-cols-[minmax(0,1fr)_10rem_7rem_2.5rem] gap-2 text-xs text-slate-500">
              <span>{t("delivery.rates.city")}</span>
              <span>{t("delivery.rates.fee")}</span>
              <span>{t("delivery.rates.days")}</span>
              <span />
            </div>
            <datalist id="rate-cities">{cities.map((c) => <option key={c} value={c} />)}</datalist>
            {rows.map((r, i) => (
              <div key={i} className="grid grid-cols-2 sm:grid-cols-[minmax(0,1fr)_10rem_7rem_2.5rem] gap-2 items-center">
                {r.city === OTHER ? (
                  <span className="col-span-2 sm:col-span-1 text-sm font-medium px-1">{t("delivery.rates.other")}</span>
                ) : (
                  <Input className="col-span-2 sm:col-span-1" list="rate-cities" aria-label={t("delivery.rates.city")}
                         value={r.city} onChange={(e) => set(i, "city", e.target.value)} />
                )}
                <Input type="number" min="0" max="500000" inputMode="numeric" aria-label={t("delivery.rates.fee")}
                       value={r.fee} onChange={(e) => set(i, "fee", e.target.value)} />
                <Input type="number" min="0" max="60" inputMode="numeric" aria-label={t("delivery.rates.days")}
                       value={r.lead_days} onChange={(e) => set(i, "lead_days", e.target.value)} />
                <Button type="button" variant="ghost" size="icon" aria-label={t("common.delete")}
                        onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>
                  <Trash className="w-4 h-4" />
                </Button>
              </div>
            ))}
            <div className="flex flex-wrap gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={addCity}>
                <Plus className="w-4 h-4 mr-1" />{t("delivery.rates.add")}
              </Button>
              {!rows.some((r) => r.city === OTHER) && (
                <Button type="button" variant="outline" size="sm" onClick={() => setRows((rs) => [...rs, blank(OTHER)])}>
                  <Plus className="w-4 h-4 mr-1" />{t("delivery.rates.other")}
                </Button>
              )}
              <Button type="button" size="sm" className="ml-auto bg-accent hover:bg-accent-hover" disabled={saving} onClick={save}>
                {saving ? "..." : t("delivery.rates.save")}
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
