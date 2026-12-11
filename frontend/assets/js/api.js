/* Thin fetch wrapper returning the backend response envelope:
   { status: "ok"|"demo"|"not_implemented"|"error", message, data, error } */
window.API = {
  async _req(method, url, body, isForm) {
    const opts = { method: method, headers: {} };
    if (body !== undefined) {
      if (isForm) { opts.body = body; }
      else { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
    }
    let res;
    try { res = await fetch(url, opts); }
    catch (err) { throw new Error("Network error — is the backend running?"); }

    let json = null;
    try { json = await res.json(); }
    catch (err) { throw new Error("Backend returned a non-JSON response (HTTP " + res.status + ")."); }

    if (!res.ok) {
      const msg = (json && json.error && json.error.message) || (json && json.message) || ("HTTP " + res.status);
      const err = new Error(msg);
      err.code = (json && json.error && json.error.code) || "HTTP_ERROR";
      throw err;
    }
    return json; // envelope
  },

  get(url) { return this._req("GET", url); },
  post(url, body) { return this._req("POST", url, body, false); },
  upload(url, formData) { return this._req("POST", url, formData, true); },
};
