/* Page: Reports & Export — HTML report generation and CSV export.
   Stage B provides a labelled demonstration HTML report and a sample CSV
   export; the full financial analysis report arrives with the engine. */
window.registerPage("reports", {
  data() {
    return {
      sections: {
        overview: true,
        allocations: true,
        trades: false,
        metrics: true,
        strategy: false,
        backtest: false,
        limitations: true,
      },
      previewHtml: null,
      previewing: false,
      previewError: null,
      generated: false,
    };
  },
  computed: {
    enabledSections() {
      return Object.keys(this.sections).filter((k) => this.sections[k]);
    },
  },
  methods: {
    async previewReport() {
      this.previewing = true;
      this.previewError = null;
      try {
        const res = await fetch("/api/report");
        if (!res.ok) throw new Error("Report request failed (HTTP " + res.status + ").");
        this.previewHtml = await res.text();
        this.generated = true;
      } catch (err) {
        this.previewError = err.message;
      } finally {
        this.previewing = false;
      }
    },
    downloadCsv() {
      const a = document.createElement("a");
      a.href = "/api/report/csv";
      a.download = "etf_rebalance_sample_export.csv";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
    },
  },
  template: `
    <div>
      <div class="banner-info">Stage B generates a <b>demonstration report</b> from the labelled synthetic sample data. The full financial analysis report (portfolio config, data provenance, optimization assumptions, trades, metrics, strategy comparison, backtesting, limitations) is produced once the engine is integrated.</div>

      <div class="grid-main-side">
        <div class="card">
          <div class="card-title">Report Configuration</div>
          <div class="field"><label><input type="checkbox" v-model="sections.overview"> Overview & key metrics</label></div>
          <div class="field"><label><input type="checkbox" v-model="sections.allocations"> Recommended allocations</label></div>
          <div class="field"><label><input type="checkbox" v-model="sections.trades"> Buy/sell transactions</label></div>
          <div class="field"><label><input type="checkbox" v-model="sections.metrics"> Risk & return metrics</label></div>
          <div class="field"><label><input type="checkbox" v-model="sections.strategy"> Strategy comparisons</label></div>
          <div class="field"><label><input type="checkbox" v-model="sections.backtest"> Multi-period backtesting</label></div>
          <div class="field"><label><input type="checkbox" v-model="sections.limitations"> Observations & limitations</label></div>
          <p class="muted small">Selected sections: {{ enabledSections.length > 0 ? enabledSections.join(", ") : "none" }}. (Engine sections are placeholders in Stage B.)</p>

          <div class="flex-between mt-16">
            <button class="btn btn-primary" :disabled="previewing" @click="previewReport">
              <span v-if="previewing" class="spin"></span> Generate HTML Report
            </button>
            <button class="btn" @click="downloadCsv">Download Sample CSV</button>
          </div>
          <div v-if="previewError" class="banner-demo mt-8">⚠ {{ previewError }}</div>
          <div v-if="generated && !previewError" class="badge teal mt-8">Report generated (demo)</div>
        </div>

        <div class="card">
          <div class="card-title">Report Preview</div>
          <iframe v-if="previewHtml" :srcdoc="previewHtml" style="width:100%;height:560px;border:1px solid var(--border-strong);border-radius:6px;background:#0A0F1E;"></iframe>
          <div v-else class="empty-state" style="min-height:300px;display:flex;flex-direction:column;justify-content:center;">
            <div class="big">No report yet</div>
            Click "Generate HTML Report" to preview the demonstration report.
          </div>
        </div>
      </div>
    </div>
  `,
});
