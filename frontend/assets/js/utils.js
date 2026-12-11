/* Formatting helpers for financial values. */
window.Fmt = {
  money: function (v, digits) {
    digits = (digits === undefined || digits === null) ? 0 : digits;
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toLocaleString("en-US", {
      style: "currency", currency: "USD",
      minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
  },
  pct: function (v, digits) {
    digits = (digits === undefined) ? 2 : digits;
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return (Number(v) * 100).toFixed(digits) + "%";
  },
  signedPct: function (v, digits) {
    digits = (digits === undefined) ? 2 : digits;
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    var s = (Number(v) * 100).toFixed(digits) + "%";
    return (Number(v) >= 0 ? "+" : "") + s;
  },
  num: function (v, digits) {
    digits = (digits === undefined) ? 2 : digits;
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return Number(v).toLocaleString("en-US", {
      minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
  },
  date: function (iso) { return iso ? String(iso).slice(0, 10) : "—"; },
};
