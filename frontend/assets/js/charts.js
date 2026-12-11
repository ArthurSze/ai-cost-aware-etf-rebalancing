/* ECharts helpers with the project dark theme. */
window.Charts = {
  COLORS: {
    teal: "#2DD4BF",
    blue: "#3B82F6",
    orange: "#F59E0B",
    grey: "#64748B",
    text: "#94A3B8",
    textStrong: "#E2E8F0",
    grid: "#18203A",
  },

  baseChart(el) {
    const chart = echarts.init(el, null, { renderer: "canvas" });
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    chart._disposeResize = onResize;
    return chart;
  },

  dispose(chart) {
    if (!chart) return;
    if (chart._disposeResize) window.removeEventListener("resize", chart._disposeResize);
    chart.dispose();
  },

  lineOption(xData, seriesList, opts) {
    opts = opts || {};
    return {
      backgroundColor: "transparent",
      tooltip: { trigger: "axis", backgroundColor: "#18203A", borderColor: "#243150", textStyle: { color: "#E2E8F0" } },
      legend: { textStyle: { color: this.COLORS.text }, top: 0, right: 0 },
      grid: { left: 12, right: 12, top: 32, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: xData, axisLine: { lineStyle: { color: this.COLORS.grid } }, axisLabel: { color: this.COLORS.text, fontSize: 10 } },
      yAxis: { type: "value", splitLine: { lineStyle: { color: this.COLORS.grid } }, axisLabel: { color: this.COLORS.text, fontSize: 10 }, scale: true },
      series: seriesList.map(function (s) {
        return Object.assign({
          type: "line", smooth: true, showSymbol: false, lineWidth: 2,
          data: s.data, name: s.name, color: s.color,
          areaStyle: s.area ? { opacity: 0.08 } : undefined,
        }, s.extra || {});
      }),
    };
  },

  donutOption(labels, values, opts) {
    opts = opts || {};
    return {
      backgroundColor: "transparent",
      tooltip: { trigger: "item", backgroundColor: "#18203A", borderColor: "#243150", textStyle: { color: "#E2E8F0" }, valueFormatter: (v) => Fmt.pct(v, 2) },
      legend: { orient: "vertical", right: 4, top: "center", textStyle: { color: this.COLORS.text } },
      color: [this.COLORS.teal, this.COLORS.blue, this.COLORS.orange, "#8B5CF6", "#EC4899", "#14B8A6", "#F43F5E", "#0EA5E9"],
      series: [{
        type: "pie", radius: ["52%", "78%"], center: ["38%", "50%"],
        label: { color: this.COLORS.text, formatter: "{b} {d}%", fontSize: 11 },
        data: labels.map(function (l, i) { return { name: l, value: values[i] }; }),
      }],
    };
  },

  barOption(xData, seriesList, opts) {
    opts = opts || {};
    return {
      backgroundColor: "transparent",
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, backgroundColor: "#18203A", borderColor: "#243150", textStyle: { color: "#E2E8F0" } },
      legend: { textStyle: { color: this.COLORS.text }, top: 0, right: 0 },
      grid: { left: 12, right: 12, top: 32, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: xData, axisLine: { lineStyle: { color: this.COLORS.grid } }, axisLabel: { color: this.COLORS.text, fontSize: 10 } },
      yAxis: { type: "value", splitLine: { lineStyle: { color: this.COLORS.grid } }, axisLabel: { color: this.COLORS.text, fontSize: 10, formatter: (v) => Fmt.pct(v, 0) } },
      series: seriesList.map(function (s) {
        return { type: "bar", name: s.name, data: s.data, color: s.color, barWidth: "38%" };
      }),
    };
  },
};
